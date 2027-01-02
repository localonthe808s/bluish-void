#!/usr/bin/env python3
"""Daily NYC-high forecast scored against the Kalshi KXHIGHNY market.

Writes /kalshi_ny.json for the Belvedere Castle popup on the CITY map.

Why a scheduled job rather than a browser fetch: Kalshi answers 403 to any
request carrying an Origin header, and our proxy worker is 403'd too, so the
page cannot reach the market live. It reads our own repo instead.

THE MODEL

    pred = max( observed_high_so_far,  damped( consensus_peak - per_model_bias ) )

  * FIVE models are averaged (NBM, ECMWF, GFS, ICON, GEM), each with its own
    rolling bias -- the mean (that model's peak - actual) over the previous 21
    scored days.  Every member beat our old single source and the average beat
    every member: MAE 1.66 -> 1.44, Brier 0.559 -> 0.491 on the real ladders.
    Removing each model's warm bias is still most of the skill.
  * the observed-so-far term is a hard physical floor.  It is one-sided, so it
    deliberately introduces a positive bias (+0.79 degF at noon) -- without it
    the forecast is near-unbiased at -0.15 but MAE is far worse, 2.64 vs 1.98.
    Do NOT "correct" that bias away; the floor is a constraint, not an error,
    and the distribution is truncated at it instead.
  * the spread is measured from the last 45 days of this model's own residuals
    at the current hour, recomputed every run.  A fixed table cannot work: the
    spread is strongly seasonal, SD 3.79 in March against 2.06 in August.
  * REJECTED, do not re-add: an intraday nudge carrying the morning's forecast
    error into the afternoon (MAE 3.07 -> 3.54; the morning error does not
    persist to the peak), and a second-stage mean correction on the residuals
    (worse in 4 of 5 months at full strength).

  * warm-ups are damped -- see point_forecast(), the strongest usable signal.

  TWO LOCKS, both well before the 11:59pm close.  Noon is the honest forecast
  and what the skill record scores.  18:00 is the call worth acting on -- the
  day has largely resolved by then and backtested accuracy jumps from 40/68 to
  53/68 (MAE 1.44 -> 0.68).

  Verified by replaying this exact model on the 68 real Kalshi ladders and
  scoring against the settlements themselves (2026-06-28..09-03):
  39/68 brackets, Brier 0.559 against 0.833 for a uniform guess.  Each fix
  compounded: the spread alone took Brier 0.628 -> 0.592 and log loss
  1.309 -> 1.134, putting reliability on the diagonal (stated 38% -> 38%
  actual, 70% -> 71%); damping warm-ups then took MAE 1.83 -> 1.66,
  bias +0.78 -> +0.20 and Brier -> 0.559.

SETTLEMENT: Central Park (CLINYC), reported in WHOLE degrees -- 1096 of 1114
observations are integers.  So "84 to 85" means the reported integer is 84 or
85, i.e. the true temperature lies in [83.5, 85.5).  Bracket edges are offset
by half a degree accordingly; getting this wrong shifts every probability.

  AND IT IS READ DIRECTLY -- see twc_today().  The rulebook says "according to
  The Weather Company", and for a long time that sentence was in the output
  string while the number was never fetched: the floor was built from the
  station's hourly METAR plus a fitted offset, a proxy that agreed on settled
  days because settled days are the ones where it had already agreed.  It is
  not a small difference and it is not a constant.  On 2026-09-05 the station
  peaked at 77, the offset was +0.71, and this model put 85.6% on "78 or below"
  and called the 1c ask an 85c edge -- while TWC held 79 and the market held
  0.5%.  With TWC in the floor the same afternoon reads 0.0% against the
  market's 0.5%.  The proxy was never checkable in the only window that pays.

Kalshi prices live in the *_dollars fields.  The legacy integer-cent fields
(yes_bid, last_price) are present but always null -- do not read them.
"""

import json, math, os, statistics, sys, urllib.parse, urllib.request, urllib.error
import io, csv, re, base64, collections, datetime, time
import threading, concurrent.futures as cf
RUN_STARTED = datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
# IF IT HANGS ANYWAY, SAY WHERE: the workflows set BV_HANG_DUMP_S a few minutes under their own time limit, and every
# thread's stack is printed to the log before GitHub kills the job (2026-11-15: two kills said only "operation was canceled")
if os.environ.get('BV_HANG_DUMP_S'):
    import faulthandler
    faulthandler.dump_traceback_later(int(os.environ['BV_HANG_DUMP_S']), exit=False)

HERE = os.path.dirname(os.path.abspath(__file__))

# Kalshi lists ~369 weather series (other cities' highs and lows, rain, snow).
# Adding one is a dict here: its series ticker, the station that settles it, the
# co-ordinates to forecast for, and the file the page reads. Everything below is
# written against a market config, never against NYC specifically. Each market
# runs isolated, so one broken feed cannot take the others down.
# Every Kalshi daily-high city market. Skill per market is unchanged by adding
# more of them, but the number of MISPRICED ranges per day scales with the count
# -- the one lever that does not require getting smarter. Each runs
# independently and writes its own file; one city's outage cannot stop the rest.
#
# The station is whatever the market's own rules name. Read them, do not guess:
# Chicago settles on CLIMDW, which is MIDWAY, not O'Hare -- the two routinely
# differ by a degree and O'Hare would have been wrong all season.
def _mkt(key, series, city, station, net, lat, lon, tz, tzl, cli, slug, wfo=None,
         skill=True, twc_geocode=False, bias_hl=None, sd_mult=1.0, drop_worst=0, wind_regime=False):
    return {'key': key, 'series': series, 'label': city + ' daily high',
            'wfo': wfo, 'skill': skill, 'twc_geocode': twc_geocode, 'bias_hl': bias_hl,
            'sd_mult': sd_mult, 'drop_worst': drop_worst, 'wind_regime': wind_regime,
            'station': station, 'network': net, 'lat': lat, 'lon': lon,
            'field': 'max_temp_f', 'tz': tz, 'tzlabel': tzl,
            'city': city, 'cli': cli,
            'url': 'https://kalshi.com/markets/%s/%s' % (series.lower(), slug),
            'out': 'kalshi_%s.json' % key.split('_')[0]}


MARKETS = [
    # NEW YORK KEEPS THE EQUAL-WEIGHT MEAN. The skill weights that lift the
    # twenty-city pool (see biases_factory) lose here on every morning hour of
    # the 67 settled days: 9 AM hit 72% equal against 64% weighted, MAE 1.05
    # against 1.09, Brier .459 against .475, and the same order at noon and
    # 2 PM. Sixty-seven days is a small court, but the equal mean is also the
    # form the 607-day refit validated, so it is the conservative choice for
    # the one market that matters most. Revisit with the live trail.
    # DROP THE TWO WORST RUNS (2026-09-15, user: "improve NYC's noon lock").
    # 536 noon days since 2025-01-01 replayed walk-forward with the
    # observations cut at the 11:51 report (scratch noon/drop_robust.py):
    # the equal mean of six hits 59.4% (parity-averaged six-rung ladder),
    # MAE 0.895, Brier .537; the mean of the four with the lowest trailing
    # 45-day MAE hits 61.1%, MAE .854, Brier .521 -- better in both halves
    # (63.8/55.0 -> 65.3/56.9), in 2026 (54.1 -> 55.6) and at 9 AM. Dropping
    # one (58.4%) or three (58.7%) is worse; windows 30-60 agree; 14 is
    # weaker. ECMWF 0.25 goes 69% of days, GEM 49%, NBM 43%, ICON 35%; HRRR
    # and GFS almost never. Inverse-MAE weights do NOT get this (58.7%, and
    # they lose the second half) -- a hard cut is what works here.
    _mkt('ny_high',  'KXHIGHNY',   'New York',     'NYC', 'NY_ASOS', 40.7789, -73.9692,
         'America/New_York',    'ET', 'CLINYC', 'highest-temperature-in-nyc', 'OKX',
         skill=False, twc_geocode=True, bias_hl=7, drop_worst=2),
    _mkt('chi_high', 'KXHIGHCHI',  'Chicago',      'MDW', 'IL_ASOS', 41.786,  -87.752,
         'America/Chicago',     'CT', 'CLIMDW', 'highest-temperature-in-chicago', 'LOT'),
    _mkt('mia_high', 'KXHIGHMIA',  'Miami',        'MIA', 'FL_ASOS', 25.791,  -80.316,
         'America/New_York',    'ET', 'CLIMIA', 'highest-temperature-in-miami', 'MFL'),
    _mkt('den_high', 'KXHIGHDEN',  'Denver',       'DEN', 'CO_ASOS', 39.847, -104.656,
         'America/Denver',      'MT', 'CLIDEN', 'highest-temperature-in-denver', 'BOU'),
    _mkt('lax_high', 'KXHIGHLAX',  'Los Angeles',  'LAX', 'CA_ASOS', 33.938, -118.389,
         'America/Los_Angeles', 'PT', 'CLILAX', 'highest-temperature-in-los-angeles', 'LOX'),
    _mkt('phl_high', 'KXHIGHPHIL', 'Philadelphia', 'PHL', 'PA_ASOS', 39.873,  -75.227,
         'America/New_York',    'ET', 'CLIPHL', 'highest-temperature-in-philadelphia', 'PHI'),
    # THIRTEEN MORE, ADDED 2026-09-06. Kalshi's newer KXHIGHT* family. Every one
    # was checked the same way before going in: the station is the one the
    # market's own rules_primary names; IEM's daily max for that station equals
    # Kalshi's published expiration_value on 8 of 8 recent settled days in all
    # thirteen; and TWC's history endpoint resolves to that station and not a
    # neighbour (obs_name checked -- the KNYC=LaGuardia trap does not recur).
    # Houston is HOBBY (CLIHOU), not Intercontinental. Dallas is DFW. Phoenix
    # keeps standard time all year, hence its own zone.
    _mkt('phx_high', 'KXHIGHTPHX',  'Phoenix',       'PHX', 'AZ_ASOS', 33.4343, -112.0116,
         'America/Phoenix',     'MST', 'CLIPHX', 'phoenix-high-temperature-daily', 'PSR'),
    _mkt('sfo_high', 'KXHIGHTSFO',  'San Francisco', 'SFO', 'CA_ASOS', 37.6190, -122.3749,
         'America/Los_Angeles', 'PT', 'CLISFO', 'san-francisco-high-temperature-daily', 'MTR'),
    _mkt('sea_high', 'KXHIGHTSEA',  'Seattle',       'SEA', 'WA_ASOS', 47.4447, -122.3144,
         'America/Los_Angeles', 'PT', 'CLISEA', 'seattle-maximum-temperature-daily', 'SEW'),
    _mkt('bos_high', 'KXHIGHTBOS',  'Boston',        'BOS', 'MA_ASOS', 42.3606,  -71.0097,
         'America/New_York',    'ET', 'CLIBOS', 'boston-maximum-daily-temperature', 'BOX'),
    _mkt('dfw_high', 'KXHIGHTDAL',  'Dallas',        'DFW', 'TX_ASOS', 32.8968,  -97.0380,
         'America/Chicago',     'CT', 'CLIDFW', 'dallas-maximum-temperature', 'FWD'),
    _mkt('msp_high', 'KXHIGHTMIN',  'Minneapolis',   'MSP', 'MN_ASOS', 44.8854,  -93.2313,
         'America/Chicago',     'CT', 'CLIMSP', 'minneapolis-daily-high-temperature', 'MPX'),
    _mkt('hou_high', 'KXHIGHTHOU',  'Houston',       'HOU', 'TX_ASOS', 29.6375,  -95.2824,
         'America/Chicago',     'CT', 'CLIHOU', 'daily-high-temperature-houston', 'HGX'),
    _mkt('sat_high', 'KXHIGHTSATX', 'San Antonio',   'SAT', 'TX_ASOS', 29.5300,  -98.4673,
         'America/Chicago',     'CT', 'CLISAT', 'san-antonio-daily-maximum-temperature', 'EWX'),
    _mkt('okc_high', 'KXHIGHTOKC',  'Oklahoma City', 'OKC', 'OK_ASOS', 35.3889,  -97.6006,
         'America/Chicago',     'CT', 'CLIOKC', 'oklahoma-city-maximum-high-temperature', 'OUN'),
    _mkt('atl_high', 'KXHIGHTATL',  'Atlanta',       'ATL', 'GA_ASOS', 33.6301,  -84.4418,
         'America/New_York',    'ET', 'CLIATL', 'atlanta-max-temperature', 'FFC'),
    _mkt('dca_high', 'KXHIGHTDC',   'Washington',    'DCA', 'VA_ASOS', 38.8472,  -77.0346,
         'America/New_York',    'ET', 'CLIDCA', 'washington-dc-daily-max-temp', 'LWX'),
    _mkt('msy_high', 'KXHIGHTNOLA', 'New Orleans',   'MSY', 'LA_ASOS', 29.9933,  -90.2511,
         'America/Chicago',     'CT', 'CLIMSY', 'new-orleans-max-temp-daily', 'LIX'),
]

# THREE CITIES, MASTERED ONE DAY AT A TIME (user, 2026-09-06: "drop all the
# cities except for the 3 we have now ... drop the rest of the baggage"). The
# other seventeen configs stay above so any can be re-admitted by adding its
# key here; their files stopped updating on 2026-09-06.
# AUSTIN DROPPED 2026-10-06 (user: "lets drop austin from kalshi, its not going well there"), and its config was
# deleted outright on 2026-10-22 (user: "remove them from the python bake scripts too"), with Las Vegas's.
# LAS VEGAS DROPPED THE SAME DAY (user: "lets remove vegas too if its not going well, we're going to focus on NY HIGH
# and LOW"). The list now lives in active.py, which every study reads too.
from active import ACTIVE                 # noqa: E402
MARKETS = [m for m in MARKETS if m['key'] in ACTIVE]

WORKERS = 1                               # markets in flight at once (see main). 1, not 4 (2026-10-02, found by the
                                          # nightly review): SD_MULT, HOURLY_PEAK_OFFSET, OFFSET_SD and the tuned
                                          # BIAS_K/SWING_DAMP/SD_FLOOR are module globals set per market, so parallel
                                          # markets read each other's -- Austin's 10-01 noon lock ran on Las Vegas's
                                          # sd_mult (sd 0.59 where its own 1.25 gave 0.98) while stamping 1.25.
BIAS_K  = int(os.environ.get('BV_BIAS_K', '30') or 30)   # days in the rolling bias window (BV_BIAS_K for backlog tests) (21 -> 30 on 2026-09-06: Brier .499 -> .491 with the skill weights, 20 cities)
BIAS_MIN = 7                              # need this many before trusting it
LOCK_HOUR = 12                            # noon ET: morning obs in hand, peak ahead
EVE_HOUR = 17                             # the overnight plan is logged from 5 PM local
TRAIL_FULL_DAYS, TRAIL_KEEP_DAYS = 14, 90     # history[].trail: full rows for 14 days, the core for 90
TRAIL_CORE = ('h', 'pred', 'sd', 'obs', 'ours', 'mkt')
FINAL_HOUR = 18                           # the actionable call, still 6 h before close

# Five-model consensus.  Every one of these beats our old single source, and
# averaging them beats every individual member: on the real ladders MAE 1.66 ->
# 1.44 and Brier 0.559 -> 0.491.  Chosen a priori as the major global/regional
# runs rather than picked by score, so there is no selection built in.  NBM is
# NOAA's own blend, the closest public thing to what the market's providers use.
# meteofrance_seamless is deliberately excluded -- clearly worst at MAE 2.19.
MODELS = ['ncep_hrrr_conus', 'ncep_nbm_conus', 'ecmwf_ifs025', 'gfs_seamless',
          'icon_seamless', 'gem_seamless']
# NOAA's two run over CONUS only and answer HTTP 400 anywhere else. The per-model
# guard would catch that, but it would burn three retries with backoff on a
# request that can never succeed, every run, for any market outside the US.
CONUS_ONLY = {'ncep_hrrr_conus', 'ncep_nbm_conus'}


def models_for(cfg):
    """The models that actually cover this market's location."""
    inside = (20.0 <= cfg['lat'] <= 55.0) and (-130.0 <= cfg['lon'] <= -60.0)
    return [m for m in MODELS if inside or m not in CONUS_ONLY]

# Spread on a call made the day before, measured over 601 days: bias -0.09,
# MAE 1.64, SD 2.19. Wider than any same-day figure because there is no
# observed floor yet and the run is a day older -- tomorrow is a genuine
# forecast, not a half-settled fact.
TOMORROW_SD = 2.19
# ... for New York. Measured per city on the same 74 days (dayahead_study.py,
# 2026-09-13): Las Vegas 1.83 and Austin 1.56, and their days land inside a
# two-degree bracket twice as often (64% within a degree against 45%). So the
# overnight ladder is priced off each city's own day-ahead court when it has
# one (dayahead.json: per-model peak biases and the residual list of their
# mean, walk-forward), and the constant above is the fallback.
DAYAHEAD_MIN_N = 30
DAYAHEAD_KERNEL = 0.5     # degF; each residual is smeared this much when it prices a bracket
SWING_DAMP = 0.05         # see point_forecast(): models overdo warm-ups
RESID_M = 45              # days of recent residuals behind the spread estimate
SD_FLOOR = 0.25
# a multiplier on the residual spread, for calibration studies (BV_SD_MULT);
# 1.0 in production until a backlog test says otherwise
SD_MULT = float(os.environ.get('BV_SD_MULT', '1.0') or 1.0)
# Fallback only, for the first runs before enough residuals accumulate. These
# came from a 173-day fit; the live model prefers its own rolling estimate
# because the spread is strongly seasonal (SD 3.8 in March, 2.1 in August), so
# any fixed table is wrong for half the year.
# Refit 2026-09-04 on 607 days spanning all twelve months, on the five-model
# consensus. The previous table came from ONE model over 173 spring-summer days
# and was far too wide -- 2.64 at noon where the consensus achieves 1.76.
# Bracket accuracy by hour on fixed 2 degF bins. REFIT on the fresh product --
# every constant here was originally fitted on the day-old run, and after that
# switch the whole table was wrong, understating the morning by 13 points. The
# shape changed too: with a same-day run the morning is already strong (57%) and
# the curve is nearly flat, so there is no longer a decisive "wait until noon"
# step. What still improves through the day is certainty, not accuracy.
HOUR_ACC = {8:57, 9:57, 10:57, 11:57, 12:59, 13:58, 14:55, 15:55, 16:56,
            17:56, 18:58, 19:58, 20:58, 21:58, 22:58}
SD_FALLBACK = {8:1.20, 9:1.20, 10:1.20, 11:1.17, 12:1.10, 13:1.01, 14:0.92,
               15:0.82, 16:0.78, 17:0.72, 18:0.66, 19:0.64, 20:0.61, 21:0.59, 22:0.58}


# Where the wall clock goes, by host. The job runs in ~70s on a laptop and hit a
# 15-minute cap on a GitHub runner at the same work, so the bottleneck is one
# upstream throttling that network and not the code. Guessing which would be
# guessing; this measures it.
# PER THREAD, since 2026-09-06: markets run concurrently (see main), and a
# process-wide table would blend one city's Open-Meteo stall into another's
# summary line. Each thread keeps its own; the report reads the caller's.
_TL = threading.local()


def _timing():
    t = getattr(_TL, 'timing', None)
    if t is None:
        t = _TL.timing = collections.defaultdict(lambda: [0.0, 0, 0])
    return t


def timing_report(reset=True):
    TIMING = _timing()
    if not TIMING:
        return ''
    parts = []
    for host, (secs, calls, retries) in sorted(TIMING.items(), key=lambda kv: -kv[1][0]):
        parts.append('%s %.0fs/%d%s' % (host, secs, calls,
                                        (' +%dretry' % retries) if retries else ''))
    out = ' | '.join(parts)
    if reset:
        TIMING.clear()
    return out


# THE LOG, ONE MARKET AT A TIME. Twenty markets printing from four threads at
# once would interleave into something no one could read back after a bad
# day, and the per-city lines are how every bug so far has been found. So a
# worker thread's print goes to its own buffer, and main writes each market's
# block out whole the moment that market finishes. Shadowing the builtin at
# module level covers every print in this file without touching them.
_print = print


def print(*a, **k):                                   # noqa: A001
    buf = getattr(_TL, 'log', None)
    if buf is None:
        return _print(*a, **k)
    buf.append(k.get('sep', ' ').join(str(x) for x in a))


# PER-HOST CONCURRENCY. With four markets in flight the first thing each one
# does is ask kalshi.com for its ladder, and four of those at once was enough:
# Chicago's very first request answered 429 three times inside eleven seconds
# and the whole market failed for the run (2026-09-06, first parallel bake).
# Two in flight per host is well inside every limit met so far and costs
# nothing measurable; the hosts not listed keep the pool's own width.
_HOST_LIMIT = {'kalshi.com': 2, 'weather.com': 2}
_HOST_SEM = {}
_SEM_LOCK = threading.Lock()


def _host_sem(host):
    with _SEM_LOCK:
        sem = _HOST_SEM.get(host)
        if sem is None:
            sem = _HOST_SEM[host] = threading.Semaphore(_HOST_LIMIT.get(host, WORKERS))
        return sem


def get(url, timeout=90, tries=3):
    """Fetch with backoff. These feeds are all third-party and all flaky at some
    point in a day; a bare retry loop hammers a struggling host instead of
    letting it recover.

    A 429 is a different failure from a timeout: the host is saying "not yet",
    and answering it with the same 1.5 s pause that a dropped socket gets is
    how a whole market disappears from a run. It gets longer waits, the host's
    own Retry-After when it sends one, and up to six attempts."""
    host = urllib.parse.urlsplit(url).netloc.split('.')[-2:]
    host = '.'.join(host)
    t0 = time.time()
    last = None
    a = 0
    while True:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'bluishvoid/1.0'})
            # A WHOLE-REQUEST DEADLINE (2026-11-15). `timeout` bounds each socket read, not the download: a host that
            # trickles bytes kept one request alive for the full 25-minute job limit, and while it held one of
            # kalshi.com's two slots every other market queued behind it (10 five-minute bakes and the nightly refit
            # killed on 11-15, after "tuned:" / "settled days"). Read in chunks; past the deadline it is a timeout
            # like any other and goes round the retry loop.
            deadline = time.time() + max(60, min(240, timeout * 2))
            with _host_sem(host):
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    parts = []
                    while True:
                        if time.time() > deadline:
                            raise TimeoutError('whole-request deadline passed (%s)' % host)
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        parts.append(chunk)
                    body = b''.join(parts)
            e = _timing()[host]
            e[0] += time.time() - t0
            e[1] += 1
            e[2] += a
            return body
        except Exception as e:
            last = e
            code = getattr(e, 'code', None)
            # A 502/503/504 is the host down for a moment, not a dropped socket
            # (2026-09-22: Kalshi's market API answered 503 to all three cities
            # in three separate five-minute runs overnight; the runs either side
            # were fine, and three tries over five seconds could not outlast a
            # thirty-second blip, so the whole job went red). It gets the 429
            # schedule: up to six attempts, 3-6-12-24-48 s between them.
            patient = code in (429, 502, 503, 504)
            limit = 6 if patient else tries
            if a + 1 >= limit:
                break
            if patient:
                wait = None
                try:
                    wait = float(e.headers.get('Retry-After'))
                except Exception:
                    pass
                # A LONG "COME BACK LATER" IS A NO FOR THIS RUN (2026-11-15): Open-Meteo answered 429 with a Retry-After
                # past the job's 25-minute limit and this slept into the kill (stack dump of run 43755107293, line 375).
                # Over a minute: stop now, the caller falls back, the next run asks again.
                if wait and wait > 60:
                    break
                time.sleep(min(wait, 30) if wait else 3.0 * (2 ** a))
            else:
                time.sleep(1.5 * (2 ** a))
            a += 1
    e = _timing()[host]
    e[0] += time.time() - t0
    e[1] += 1
    e[2] += a
    raise last


def get_json(url, **kw):
    return json.loads(get(url, **kw))


def local_now(cfg):
    """Wall-clock time where the market settles.

    These markets settle on the local calendar day, so every hour comparison --
    the noon lock, the 6pm call, which forecast hours are still ahead -- has to
    be in the station's own zone, not ours. Falls back to a fixed US-Eastern
    offset only if the tz database is unavailable.
    """
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo(cfg.get('tz', 'America/New_York'))).replace(tzinfo=None)
    except Exception:
        u = datetime.datetime.utcnow()
        return u - datetime.timedelta(hours=4 if 3 <= u.month <= 11 else 5)


# ---------------------------------------------------------------- market ----
def event_ticker(cfg, d):
    return '%s-%s' % (cfg['series'], d.strftime('%y%b%d').upper())


def market_state(cfg, rows, now):
    """Where a day's market is in its life: not open yet, trading, or closed.

    Each day's ladder is listed at 10am local the day before and trades until
    about 1am the night after -- a 15 hour overlap, not the 10 first assumed --
    so between 1am and 10am only ONE of the two is live. Saying which is the difference between 'no bet' meaning we see no
    value and 'no bet' meaning the market does not exist yet.
    """
    if not rows:
        # the ladder for a day is listed at 10am local the day before
        return {'status': 'not_open', 'opens': '10 AM'}
    def local(iso):
        if not iso:
            return None
        try:
            u = datetime.datetime.strptime(iso[:19], '%Y-%m-%dT%H:%M:%S')
        except Exception:
            return None
        off = 4 if 3 <= u.month <= 11 else 5      # the tz label's own offset
        return u - datetime.timedelta(hours=off)
    o, c = local(rows[0].get('open')), local(rows[0].get('close'))
    st = 'open'
    if o and now < o:
        st = 'not_open'
    elif c and now >= c:
        st = 'closed'
    return {'status': st,
            'opens': o.strftime('%a %-I %p').upper() if o else None,
            'closes': c.strftime('%a %-I %p').upper() if c else None}


def book_depth(ticker):
    """Contracts available at the best price, each way -> (yes_size, no_size).

    Sizing advice is worthless if the book cannot fill it, and this book is
    thin: often under a hundred contracts at the touch. Note the crossing --
    the size you can BUY yes at sits on the no side of the book, and the other
    way round.
    """
    try:
        # depth=1 returns the LOWEST level, not the best -- the levels come back
        # ascending, so the touch is the last one. Ask for enough to contain it.
        o = (get_json('https://api.elections.kalshi.com/trade-api/v2/markets/%s'
                      '/orderbook?depth=20' % ticker, timeout=45).get('orderbook_fp') or {})
    except Exception:
        return None, None
    return o


def fetch_market(cfg, ev):
    d = get_json('https://api.elections.kalshi.com/trade-api/v2/markets'
                 '?series_ticker=%s&status=open&limit=60' % cfg['series'])
    out = []
    for m in d.get('markets', []):
        if m.get('event_ticker') != ev:
            continue
        f, c = m.get('floor_strike'), m.get('cap_strike')
        st = m.get('strike_type')
        # Kalshi states the OPEN bounds as strict: cap_strike 82 on a `less`
        # market is "below 82", i.e. the integer 81 or under; floor_strike 89
        # on `greater` is "above 89", i.e. 90 or over.  Reading those strikes
        # literally shifts both tails a whole degree.
        if st == 'between':
            lo, hi = float(f), float(c)
        elif st in ('less', 'less_or_equal'):
            hi = float(c if c is not None else f)
            lo, hi = None, hi - (1.0 if st == 'less' else 0.0)
        else:                                     # greater / greater_or_equal
            lo = float(f)
            lo, hi = lo + (1.0 if st == 'greater' else 0.0), None
        bid = float(m.get('yes_bid_dollars') or 0)
        ask = float(m.get('yes_ask_dollars') or 0)
        # the other half of the instrument: you can also buy NO, which pays out
        # when this range does NOT happen. On a six-way ladder that is usually
        # where the value is -- there are five ways to be right instead of one.
        nbid = float(m.get('no_bid_dollars') or 0)
        nask = float(m.get('no_ask_dollars') or 0)
        # how much can actually be bought at those prices
        ysz = nsz = None
        ob = book_depth(m['ticker'])
        if ob:
            def _at(side, price):
                return sum(float(q) for pr, q in (ob.get(side) or [])
                           if abs(float(pr) - price) < 0.011)
            ysz = _at('no_dollars', round(1 - ask, 2)) if 0 < ask < 1 else 0
            nsz = _at('yes_dollars', round(1 - nask, 2)) if 0 < nask < 1 else 0
        out.append({
            'ticker': m['ticker'], 'label': m.get('yes_sub_title') or '',
            'lo': lo, 'hi': hi, 'bid': bid, 'ask': ask,
            'nbid': nbid, 'nask': nask, 'ysize': ysz, 'nsize': nsz,
            'mid': round((bid + ask) / 2, 4),
            'vol': float(m.get('volume_fp') or 0),
            # OPEN INTEREST is the pool: contracts currently held, each of which
            # settles at a dollar, so the count IS the money riding on this rung.
            # Volume counts every trade including the ones already closed out, so
            # it says how busy the market has been rather than how much is on it.
            'oi': float(m.get('open_interest_fp') or m.get('open_interest') or 0),
            'close': m.get('close_time'), 'open': m.get('open_time'),
        })
    out.sort(key=lambda r: (r['lo'] if r['lo'] is not None else -999))
    return out


# ------------------------------------------------------------- observed ----
# TRUTH SOURCE.  IEM's daily.json max_tmpf, rounded, landed in the bracket
# Kalshi actually settled on **68 of 68** settled markets (2026-06-28..09-03).
# It is also a RUNNING max during the current day, so the same field serves as
# both the settlement truth and today's floor.
#
# Do NOT compute the max from the hourly asos.py stream: the routine METAR
# misses the intra-hour peak and reads 1-2 degF LOW on 22 of 34 days (adding
# report_type=1..4 does not fix it).  An earlier calibration built on that
# stream reported MAE 1.54 / 56% when the truth was really MAE 1.93 / 49%.
# The hourly stream misses the intra-hour peak, so a running max taken from it
# needs lifting. Use the MEAN gap (0.62), not the median (1.0): this is an
# estimate of the true running max, not a bound on it, and the median overshot.
# With 1.0 the prediction sat +0.29 degF above the eventual high on days the
# floor was binding, which pushed real probability into brackets the day had
# already walked past -- 6% on a bracket that empirically never happened.
OFFSET_DEFAULT = 0.70          # fallback until a market has 40 days of its own
HOURLY_PEAK_OFFSET = OFFSET_DEFAULT
# Spread of that same gap. The residuals are measured against a floor built as
# hourly + offset, so they carry this noise; today's floor is the exact running
# max and carries none of it. On days the floor is binding the measured spread
# (0.75-0.88) is almost entirely this term -- deconvolving leaves ~0.3, which is
# what matches the empirical record: the high never rose 1.5 degF further after
# the floor was set, yet an un-deconvolved spread put 6% on a bracket that far
# out. Only applied when the floor is both binding and exact.
OFFSET_SD_DEFAULT = 0.65
OFFSET_SD = OFFSET_SD_DEFAULT
EXACT_FLOOR_SD_MIN = 0.30


def climate_day_start(cfg, day):
    """First hour of the NWS climate day, in the station's LOCAL clock.

    Settlement is the next-morning NWS Climate Report (CLI), whose period is
    12:00 AM - 11:59 PM **Local Standard Time**. Under daylight saving that is
    1:00 AM - 12:59 AM on the local clock, so the midnight hour belongs to the
    PREVIOUS climate day. Ignoring this inflates the morning floor on 23% of
    days by ~1.6 degF, and changes the day's max outright on 10 of 187 days --
    five of them in March-May, when a warm front can put the peak just after
    midnight. Summer hides it: 0 of 77 settled days diverged.
    """
    try:
        from zoneinfo import ZoneInfo
        z = ZoneInfo(cfg.get('tz', 'America/New_York'))
        noon = datetime.datetime(day.year, day.month, day.day, 12, tzinfo=z)
        return 1 if (noon.dst() or datetime.timedelta(0)) else 0
    except Exception:
        return 1 if 3 <= day.month <= 11 else 0


def own5_past(ex, own5):
    """The exact figure, moved by the 5-minute maximum only when that sits a whole degree past it: the feed is
    whole-degree Celsius on most reports, so 98.6 is 37 C and anything from 97.7 to 99.5 F."""
    if ex is not None and own5 is not None and own5 >= round(ex) + 0.95:
        return own5
    return ex


def decided_by_exact(hour, peak_done, exacts, rmax, own5, hourly=None):
    """The day's figure once it is decided by an exact reading, else None -- the rule is argued where it
    is used ("DECIDED BY AN EXACT FIGURE"). Pure, so the trail can replay it.

    `exacts` holds figures or (figure, as-of local hour) pairs. AN EXACT FIGURE IS EXACT ONLY UP TO ITS OWN
    AS-OF TIME (2026-09-30): with `hourly` ({hour: degF}, the :51 reports) in hand it stands only if every
    report taken after that time is at least a degree under it. A figure with no as-of time is taken to
    reach no further than the warmest hourly report."""
    if hour < 16 or not peak_done or not peak_done.get('cooling') or (peak_done.get('p') or 0) < 0.95 \
            or peak_done.get('last') is None:
        return None
    exs = [(x if isinstance(x, (tuple, list)) else (x, None)) for x in exacts]
    exs = [(v, a) for v, a in exs if v is not None]
    if not exs:
        return None
    ex = max(v for v, a in exs)
    if peak_done['last'] > ex - 2.0 or (rmax is not None and rmax > ex + 0.5):
        return None
    if hourly:
        _hs = {h: v for h, v in hourly.items() if v is not None}
        _pk = max(_hs, key=lambda h: (_hs[h], -h)) if _hs else None
        # the latest as-of among the figures that say the same whole degree; an undated one reaches the
        # hour before the warmest report, so that report itself has to sit a degree under it
        _asof = max((a if a is not None else (_pk - 0.5 if _pk is not None else -1.0))
                    for v, a in exs if v >= ex - 0.5)
        if any(v > ex - 1.0 for h, v in _hs.items() if h + 0.85 > _asof):
            return None
    return own5_past(ex, own5)


def iem_today_floor(v, hours, h0, rmax):
    """IEM's running daily maximum for today, or None when it may be the PREVIOUS climate day's.

    IEM keys its daily row by the calendar day on the local clock; the climate day runs on STANDARD time, so under
    daylight saving the midnight hour (00:00-00:59) belongs to yesterday's climate day. At 12:56 AM on 2026-10-02
    IEM's 10-02 row held 72.0 -- the 12:51 AM reading -- and the bake took it as today's floor. Harmless under an
    83 forecast; on a day that is warmest at midnight and cools behind a front (10 of 187 days change their maximum
    this way, see climate_day_start) it would sit above the true high and delete the bracket that settles, all day.
    So: when a report from before the climate day starts reaches IEM's figure and no report inside the day does,
    IEM's figure is not used."""
    if v is None or not h0:
        return v
    pre = [x for h, x in hours.items() if h < h0 and x is not None]
    if pre and max(pre) >= v - 0.5 and (rmax is None or rmax < v - 0.5):
        return None
    return v


def running_max(obh, key, hour, h0):
    """Warmest reading so far on the climate day, from the hourly stream."""
    v = [x for h, x in (obh.get(key) or {}).items() if h0 <= h <= hour]
    return max(v) if v else None


def daily_series(cfg, start, end):
    """Settling temperature per day -> {'YYYY-MM-DD': degF}, including today's
    running value.

    Uses the date-ranged endpoint, not `daily.json` with no date: that returns
    the station's whole archive back to 1943 -- **8.8 MB on every run**, twenty
    times a day, for the ~75 days actually needed. The ranged form is 15 KB and
    was checked to agree with it exactly, today's running max included.
    """
    u = ('https://mesonet.agron.iastate.edu/cgi-bin/request/daily.py'
         '?network=%s&stations=%s&year1=%d&month1=%d&day1=%d'
         '&year2=%d&month2=%d&day2=%d&format=comma'
         % (cfg['network'], cfg['station'], start.year, start.month, start.day,
            end.year, end.month, end.day))
    out = {}
    for r in csv.DictReader(io.StringIO(get(u, timeout=120).decode())):
        v = r.get(cfg['field'])
        if v not in (None, '', 'M', 'None'):
            try:
                out[r['day']] = float(v)
            except ValueError:
                pass
    return out


# THE OFFICIAL HIGH, FOR THE STUDIES (2026-11-01). IEM's daily summary above is the climate report's high in 2026
# (0 of 267 New York days differ) but for 2024-2025 it is the maximum of the HOURLY readings on most days (189 of
# 306 differ in 2024, 158 of 363 in 2025), which sits a degree under the settlement about half the time. Every table
# fitted on those years learned a truth ~0.55 F too cold and noisier than the real one: re-run on the climate
# reports, the kernel's noon gain fell from 0.027 to 0.005 Brier and its ruling flipped to NORMAL, while the wind
# regime's table survived within 0.04 F. The reports themselves are on IEM's cli.py, one keyless call per year.
def cli_highs(cfg, since_year, cache_dir):
    """{'YYYY-MM-DD': degF} from the NWS climate reports (what settles) for cfg's station, since_year to today.
    Past years are cached for good in cache_dir; the current year is refreshed after 20 hours."""
    icao = cfg.get('icao') or ('K' + cfg['station'])      # KNYC; cfg['cli'] is the product id (CLINYC), which cli.py rejects
    this_year = int(time.strftime('%Y'))
    out = {}
    for y in range(int(since_year), this_year + 1):
        p = os.path.join(cache_dir, 'cli_%s_%d.json' % (icao, y))
        fresh = os.path.exists(p) and (y < this_year or time.time() - os.path.getmtime(p) < 20 * 3600)
        if not fresh:
            try:
                raw = get('https://mesonet.agron.iastate.edu/json/cli.py?station=%s&year=%d' % (icao, y), timeout=120)
                json.loads(raw)                      # whole, before it is written
                with open(p, 'wb') as fh:
                    fh.write(raw)
            except Exception as e:
                if not os.path.exists(p):
                    print('cli_highs: %s %d unavailable (%s)' % (icao, y, e))
                    continue
        for r in (json.load(open(p)).get('results') or []):
            if r.get('high') is not None:
                try:
                    out[r['valid']] = float(r['high'])
                except (ValueError, TypeError):
                    pass
    return out


def overlay_cli(truth, cfg, cache_dir, since_year=None):
    """`truth` with every day a climate report covers replaced by the report's high. Days without one (today's
    running value, a missing report) keep what they had. Prints how many days moved, so the log shows it."""
    if not truth:
        return truth
    cli = cli_highs(cfg, since_year or min(truth)[:4], cache_dir)
    moved = sum(1 for d in truth if d in cli and cli[d] != truth[d])
    for d in list(truth):
        if d in cli:
            truth[d] = cli[d]
    print('%s truth: %d of %d days corrected to the climate report' % (cfg.get('key') or cfg['station'], moved, len(truth)))
    return truth


# THE LIVE OBSERVATION, AHEAD OF IEM.
#
# IEM is the archive and the settlement truth, but it publishes each :51 report
# late -- 10-15 minutes on a good afternoon, and on 2026-09-05 it stalled for
# over two hours. The market reads METAR directly and reprices within three
# minutes of the report (measured: minute :54 carries 4.6x the movement of an
# average minute), so a bake on IEM alone is trading against people who can see
# an observation it cannot.
#
# That gap cost something real. At 13:19 the panel recommended betting against
# a position, off an 11:51 reading, while the market -- holding the 12:51 -- had
# moved its odds forty points. The disagreement it was selling was not an edge,
# it was the hour it was blind for.
#
# So: aviationweather.gov first, IEM behind it. Keyless, no CORS problem for a
# job that runs server-side, and it had the 15:51 report five minutes after it
# was taken. IEM stays the archive and stays the settlement truth -- this only
# fills in TODAY's most recent hours, and only where it is actually newer.
def metar_today(cfg, day):
    """{hour: degF} for `day` from the live METAR feed, or {} if unavailable.

    reportTime in this API is rounded UP to the hour, so it cannot be used to
    place an observation: a :51 report comes back stamped as the next hour. The
    raw METAR carries its own DDHHMMZ group and that is what is parsed here.
    """
    from zoneinfo import ZoneInfo          # imported locally, as elsewhere here
    icao = cfg.get('icao') or ('K' + cfg['station'])
    try:
        j = get_json('https://aviationweather.gov/api/data/metar?ids=%s&format=json&hours=12'
                     % icao, timeout=45)
    except Exception as e:
        print('metar: %s unavailable (%s)' % (icao, e))
        return {}
    out = {}
    for m in (j or []):
        t = m.get('temp')
        if t is None:
            continue
        raw = str(m.get('rawOb') or '')
        stamp = None
        for tok in raw.split():
            if len(tok) == 7 and tok.endswith('Z') and tok[:6].isdigit():
                stamp = tok
                break
        if not stamp:
            continue
        try:
            utc = datetime.datetime(day.year, day.month, day.day,
                                    int(stamp[2:4]), int(stamp[4:6]),
                                    tzinfo=datetime.timezone.utc)
            # the day-of-month in the group settles which UTC date it belongs to
            utc = utc.replace(day=int(stamp[0:2]))
        except Exception:
            continue
        loc = utc.astimezone(ZoneInfo(cfg.get('tz', 'America/New_York')))
        if loc.date() != day:
            continue
        # TWO DECIMALS, AND THEY ARE EXACT. The ASOS reports Celsius to a
        # tenth, and a tenth of a C is 0.18 F -- so every reading lands on a
        # hundredth of a degree F and never on a whole one. Rounding to a
        # tenth here printed 2026-09-08's peak 26.1 C as 79.0 when it was
        # 78.98, and the panel then showed it as "79" -- a settled-looking
        # number that hid how far the 80 bracket really was (26.4 C).
        f = round(float(t) * 9.0 / 5.0 + 32.0, 2)
        out[loc.hour] = max(out.get(loc.hour, -99.0), f)
        # the day's latest report also gives the regime the trail logs (2026-09-07):
        # wind, present weather, sky cover -- the rain-day blind spot's raw material
        if utc > _METAR_LATEST.get(icao, {}).get('_utc', datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc)):
            cl = m.get('clouds') or []
            _METAR_LATEST[icao] = {'_utc': utc, 'at': loc.strftime('%H:%M'), 'wdir': m.get('wdir'), 'wspd': m.get('wspd'),
                                   'wx': m.get('wxString') or None, 'cover': (cl[-1].get('cover') if cl else None),
                                   'rain': bool(m.get('wxString') and ('RA' in str(m.get('wxString')) or 'TS' in str(m.get('wxString')) or 'DZ' in str(m.get('wxString'))))}
    return out


_METAR_LATEST = {}
def metar_regime(cfg):
    icao = cfg.get('icao') or ('K' + cfg['station'])
    r = dict(_METAR_LATEST.get(icao) or {})
    r.pop('_utc', None)
    return r or None


# THE SETTLEMENT FEED ITSELF, NOT A PROXY FOR IT.
#
# Everything else here measures the weather. This reads the number the market
# pays on. The rulebook settles on the official daily figure "according to The
# Weather Company", and TWC publishes its own running maximum for the day --
# temperatureMaxSince7Am -- on the same public endpoint weather.com serves. That
# is the settled quantity, live, the night before the CLI report exists.
#
# It is NOT the station's METAR, and the gap is not a constant an offset can
# absorb. TWC minus the day's METAR peak, all seven markets, 16:40 ET on
# 2026-09-05:
#
#     New York      +2.0        Denver         -0.0
#     Chicago       +4.0        Los Angeles    -1.1
#     Miami         -1.0        Philadelphia   -0.0
#     Austin        +0.9
#
# New York that afternoon is the whole argument. METAR peaked at 77, the fitted
# offset was +0.71, and "78 or below" traded at 85c on the strength of it. TWC
# printed 79; the market repriced to 2c inside a minute. Every ladder built on
# the hourly stream was on the wrong side of a bracket edge, and no amount of
# freshness in that stream would have helped -- it was the wrong measurement.
#
# Whole degrees, like the settlement, so 79 means [78.5, 79.5) and the
# half-degree bracket convention above applies unchanged.
#
# `language` is a REQUIRED parameter. Without it the endpoint answers HTTP 400
# with every field null, which reads exactly like a station outage rather than a
# malformed request -- it cost an hour here. `icaoCode` pins the station the
# market's rules name; `geocode` snaps to a nearest-station blend and disagreed
# on Denver and Los Angeles in that same sample.
TWC_KEY = '5c241d89f91274015a577e3e17d43370'   # the key weather.com's own site ships
# THE KEYED API, BACKED OFF (2026-11-01): it has answered 401 since 10-21, and every five-minute bake still spent
# ~20 s and 15 requests (with retries) asking it three times. After a refusal the keyed calls are skipped for
# TWC_BACKOFF_H; the stamp rides in the head file (twc_dead) so a fresh CI checkout remembers it. The keyless
# portal is untouched and recovery is automatic: one call a day.
TWC_BACKOFF_H = 24
_TWC_DEAD = {}


def twc_keyed_ok():
    at = _TWC_DEAD.get('at')
    return not at or (time.time() - float(at)) > TWC_BACKOFF_H * 3600


def twc_keyed_refused(e):
    s = str(e)
    if '401' in s or '403' in s:
        _TWC_DEAD.update({'at': time.time(), 'why': s[:80]})


# The running max is the right quantity but the WRONG FIELD ON ITS OWN.
# temperatureMaxSince7Am is what weather.com prints, and on 2026-09-05 it read
# 86 for Chicago while TWC's own observation history for the same station
# peaked at 83 and the market sat at 99% on "83 to 84". Trusting it alone put
# the floor four degrees high -- which is worse than the proxy it replaced,
# because a floor that is too HIGH deletes the bracket the day actually lands
# in. New York the same afternoon: max7 79, history 79, market 79-80. The field
# is right when it agrees with the history and unusable when it does not.
#
# So the history is the spine and max7 is corroboration. The history is TWC's
# own observation series -- hourly plus specials, the same shape as METAR, and
# therefore sampled: it can miss a peak between reports, which is exactly what
# HOURLY_PEAK_OFFSET exists for. max7 is a true running max and should sit at or
# a little above it. A little above is the intra-hour peak and is believed; far
# above is a broken aggregate and is dropped.
TWC_MAX7_TOL = 1.5     # degF above the history that an intra-hour peak can explain

# THE CLIMATE DAY, UNRESOLVED AND DELIBERATELY NOT GUESSED AT.
# climate_day_start() drops the midnight hour, because the NWS climate day runs
# 1am-12:59am local STANDARD time. Chicago on 2026-09-05 read 83 at 00:53 CT and
# the market settled that day on 83-84, which is the calendar day including it.
# One day is not enough to overturn a rule fitted on 187, so this window is used
# for the TWC floor only and climate_day_start() is left exactly as it was.
def twc_history(cfg, day):
    """TWC's own observations for `day`, local calendar day -> [degF].

    v1 rather than v3: it is the only form that returns the series instead of a
    single current reading, and the series is what makes max7 checkable.
    """
    from zoneinfo import ZoneInfo
    icao = cfg.get('icao') or ('K' + cfg['station'])
    z = ZoneInfo(cfg.get('tz', 'America/New_York'))
    # THE KNYC LOCATION KEY RETURNS LAGUARDIA. `v1/location/KNYC:9:US` answers
    # with obs_name "New York/LaGuardia", key KLGA -- re-confirmed 2026-09-06 --
    # so for the one market that matters the "TWC history" on the panel was a
    # different airport (it read 79 on 2026-09-05 only because LaGuardia and
    # the park happened to peak alike; IEM had LGA 80). The geocode form of
    # the same endpoint resolves to "New York/Central Park", key KNYC. Used
    # only where a market says so: elsewhere the ICAO form is right and the
    # geocode form can snap to a neighbour.
    if cfg.get('twc_geocode'):
        u = ('https://api.weather.com/v1/geocode/%.4f/%.4f/observations/'
             'historical.json?apiKey=%s&units=e&startDate=%s'
             % (cfg['lat'], cfg['lon'], TWC_KEY, day.strftime('%Y%m%d')))
    else:
        u = ('https://api.weather.com/v1/location/%s:9:US/observations/'
             'historical.json?apiKey=%s&units=e&startDate=%s'
             % (icao, TWC_KEY, day.strftime('%Y%m%d')))
    if not twc_keyed_ok():
        return twc_portal_history(cfg, day)
    try:
        j = get_json(u, timeout=45)
    except Exception as e:
        twc_keyed_refused(e)
        print('twc history: %s unavailable (%s)' % (icao, e))
        return twc_portal_history(cfg, day)
    out = []
    for o in (j or {}).get('observations') or []:
        t, v = o.get('temp'), o.get('valid_time_gmt')
        if not isinstance(t, (int, float)) or not isinstance(v, (int, float)):
            continue
        if datetime.datetime.fromtimestamp(v, datetime.timezone.utc)\
                            .astimezone(z).date() == day:
            out.append(float(t))
    return out


# THE FRONT THAT CROSSES THE CLIMATE DAY'S FIRST MINUTE (2026-10-17). Under daylight time the climate day starts at
# 1:00 AM local, and the hourly stream's first reading inside it is the 1:51. Everything above trusts that the minutes
# before it are "night, which cannot hold a daily maximum". On 2026-10-17 they held it: Central Park read 63 at 12:51 AM
# (the PREVIOUS climate day) and 58 at 1:51 AM; a cold front reached LaGuardia and JFK at about 1:25 AM, so the park was
# still about 62-63 for the climate day's first twenty minutes. The model, seeing 58 and falling, printed "61 or below"
# at 100% against a market at 85% on 62-63 -- and TWC's own "63" could not help, since its calendar-day history counts
# the 12:51 reading too.
# When the last reading before the boundary sits more than a degree over everything inside the day, the day's high is
# somewhere between the two. Where it lands is read off the neighbouring 5-minute stations (New York's three airports):
# the park's 12:51 reading carried forward by how much they changed between their own :51 and the boundary minute. The
# estimate is a CENTRE with a spread, never a floor; today's climate report (which covers the whole climate day) settles it.
NBR5 = {'ny': ['KLGA', 'KJFK', 'KEWR']}
BOUNDARY_URL = 'https://bluish-void-kalshi-cron.junkyjunkjunkjunkjunk.workers.dev/boundary'


def boundary_straddle(cfg, day, obh, tkey, h0, rmax, sign=1):
    """sign=-1 for the lows, whose obh/rmax arrive negated: the airports' deltas are negated to match, and the
    same test then reads 'the 12:51 reading sat more than a degree BELOW everything inside the day'."""
    if not h0 or rmax is None:
        return None
    prev = (obh.get(tkey) or {}).get(h0 - 1)
    if prev is None or prev <= rmax + 1.0:
        return None
    from zoneinfo import ZoneInfo
    z = ZoneInfo(cfg.get('tz', 'America/New_York')); utc = datetime.timezone.utc
    b = datetime.datetime(day.year, day.month, day.day, h0, tzinfo=z).astimezone(utc)
    p51 = b - datetime.timedelta(minutes=9)
    deltas = []
    # THE WORKER'S OWN RECORD FIRST (2026-10-17): it reads the window at 1:10, 1:25 and 1:40 AM and keeps it a year,
    # where api.weather.gov keeps about a week. The live read below is the fallback.
    if cfg['key'].startswith('ny'):
        try:
            rec = get_json(BOUNDARY_URL + '?d=' + day.isoformat(), timeout=15) or {}
            deltas = [sign * v['delta'] for k, v in (rec.get('st') or {}).items()
                      if k != 'KNYC' and isinstance(v, dict) and isinstance(v.get('delta'), (int, float))]
        except Exception as e:
            print('straddle: boundary record unavailable (%s)' % e)
    for st in ([] if deltas else NBR5.get(cfg['key'].split('_')[0], [])):
        try:
            j = get_json('https://api.weather.gov/stations/%s/observations?start=%s&end=%s' % (
                st, (b - datetime.timedelta(minutes=20)).strftime('%Y-%m-%dT%H:%M:%SZ'), (b + datetime.timedelta(minutes=15)).strftime('%Y-%m-%dT%H:%M:%SZ')), timeout=30)
        except Exception as e:
            print('straddle: %s unavailable (%s)' % (st, e)); continue
        rows = []
        for f in (j or {}).get('features') or []:
            pr = f.get('properties') or {}; v = (pr.get('temperature') or {}).get('value')
            try: t = datetime.datetime.fromisoformat(pr['timestamp'].replace('Z', '+00:00'))
            except Exception: continue
            if isinstance(v, (int, float)): rows.append((t, v * 9 / 5 + 32))
        a = [r for r in rows if abs((r[0] - p51).total_seconds()) <= 240]
        c = sorted([r for r in rows if datetime.timedelta(0) <= r[0] - b <= datetime.timedelta(minutes=10)])
        if a and c:
            deltas.append(sign * (c[0][1] - min(a, key=lambda r: abs((r[0] - p51).total_seconds()))[1]))
    # MEASURED (2026-10-17, 40 daylight-time front nights 2015-2026 in Central Park's hourly record and the settled CLI):
    # the settled high minus the park's own 12:51 reading was 0 on 22 nights, -1 on 10, +1 on 4, +-2/3 on 4 -- mean -0.19,
    # spread 0.91. The 12:51 reading IS the estimate; the air rarely falls far in the nine minutes before the boundary, the
    # front usually arriving after it. The midpoint between it and the day's later readings, the old fallback, ran 1.3
    # low.
    # THE AIRPORTS DO NOT HELP (same 40 nights, re-run with their 1-minute record): the 12:51 reading alone missed the
    # settlement by 0.91 (36 of 40 within a degree); nudged by the airports' change to 1:00 by 0.99 (34 of 38); the park's
    # own 1:00 minute by 2.20 (the high often lands a few minutes after). So the estimate is the 12:51 reading less its
    # measured 0.2 bias; the airports' change is kept in the record, not used.
    dmed = None
    if deltas:
        deltas.sort(); dmed = deltas[len(deltas) // 2]
    est = max(rmax, prev - 0.2); sd = 0.9
    print('%s straddle: %.1f before the climate day, %.1f inside it; airports moved %s by the boundary -> centre %.1f, spread %.2f'
          % (cfg['key'], sign * prev, sign * rmax, 'n/a' if dmed is None else '%+.1f' % (sign * dmed), sign * est, sd))
    return {'prev': round(prev, 1), 'inside': round(rmax, 1), 'est': round(est, 1), 'sd': round(sd, 2), 'n': len(deltas), 'delta': None if dmed is None else round(dmed, 1)}


def day_context(daily, fcm, biases, today, low=False):
    """THE WEEK AROUND THE DAY (2026-10-17), for the card: the last four settled days, the next two days the runs
    see (bias-corrected, median across runs), and the swing between them. Context, not an input: measured over 108
    highs and 102 lows, the noon lock's error barely moves with the trend (-0.3 to +0.6 F across cooling to warming),
    so nothing here shifts the prediction. What a big swing DOES do is put the extreme at the climate day's edge --
    a high at 1 AM ahead of a front, a low at 12:59 AM behind one -- which boundary_straddle handles.
    `daily`, `fcm` and `biases` in the caller's own sign (the lows pass them negated, with low=True)."""
    sg = -1 if low else 1
    past = []
    for i in range(4, 0, -1):
        k = (today - datetime.timedelta(days=i)).isoformat()
        if daily.get(k) is not None:
            past.append([k, round(sg * daily[k], 1)])
    nxt = []
    for i in (1, 2):
        k = (today + datetime.timedelta(days=i)).isoformat()
        vs = []
        for m, runs in fcm.items():
            hrs = (runs or {}).get(k) or {}
            if len(hrs) < 18:
                continue
            b = (biases or {}).get(m)
            vs.append(max(hrs.values()) - (b if isinstance(b, (int, float)) else 0.0))
        if vs:
            vs.sort(); nxt.append([k, round(sg * vs[len(vs) // 2], 1)])
    if len(past) < 2 or not nxt:
        return None
    swing = round(statistics.mean(v for _, v in nxt) - statistics.mean(v for _, v in past[-2:]), 1)
    word = 'COOLING' if swing <= -4 else 'WARMING' if swing >= 4 else 'STEADY'
    return {'past': past, 'next': nxt, 'swing': swing, 'trend': word}


# THE STATION'S OWN RUNNING MAXIMUM, TO THE MINUTE (2026-10-22). The ASOS Daily Summary Message (DSMNYC) is
# the instrument's max so far and the minute it was set, sent at 20:15Z (data through 3 PM standard time) and
# 21:15Z (4 PM), the final at ~05:15Z, and corrections for older days at ~05:30Z (marked COR, so the date field
# decides). 10-22: "KNYC DS 1500 22/10 671449/" -- 67 at 2:49 PM standard (3:49 EDT) -- while the hourly reports
# topped out at 66.0 and the six-hour group carrying 67 came at 7:51 PM. Same sensor as the climate report,
# which is computed from it, so it is an exact figure with an as-of time, exactly like the preliminary report.
# Whole degrees F. Iowa State takes it off NOAAPort within seconds (api.weather.gov files it as RTP, not DSM).
_DSM_RE = re.compile(r'(?m)^(K[A-Z0-9]{3}) DS (?:COR )?(?:(\d{4}) )?(\d{2})/(\d{2}) (M?\d{1,3})(\d{4})/')


def dsm_today(cfg, day):
    """{'max', 'at' (local HH:MM), 'asof' (local hour, 99 = final), 'raw'} for `day`, else None."""
    pil = 'DSM' + (cfg.get('cli') or '')[3:]
    icao = cfg.get('icao') or ('K' + cfg['station'])
    if pil == 'DSM':
        return None
    try:
        raw = get('https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py?pil=%s&limit=8&fmt=text' % pil,
                  timeout=30).decode('utf-8', 'replace')
    except Exception as e:
        print('dsm: %s unavailable (%s)' % (pil, e))
        return None
    from zoneinfo import ZoneInfo
    z = ZoneInfo(cfg.get('tz', 'America/New_York'))
    # standard-time clock: the message's times are LST all year
    dst = 1 if datetime.datetime(day.year, day.month, day.day, 12, tzinfo=z).dst() else 0
    best = None
    for m in _DSM_RE.finditer(raw):
        st, hhmm, dd, mm, t, at = m.groups()
        if st != icao or int(dd) != day.day or int(mm) != day.month:
            continue
        v = -int(t[1:]) if t.startswith('M') else int(t)
        asof = 99.0 if hhmm is None else int(hhmm[:2]) + dst + int(hhmm[2:]) / 60.0
        h, mi = int(at[:2]) + dst, int(at[2:])
        row = {'max': float(v), 'at': '%d:%02d' % (h, mi), 'asof': asof, 'raw': m.group(0)}
        if best is None or asof > best['asof']:
            best = row
    return best


# NYS MESONET "MANH" (2026-10-22): the nearest fast public sensor to Belvedere Castle -- a rooftop 1.3 km SSE
# (40.7675, -73.9645), 5-minute air temperature about 5 minutes behind, keyless. NOT the settlement sensor:
# siting class 5 (rooftop, artificial heat), and over 174 days (05-01..10-21) its daily max ran +0.65 F over
# the settled high with an SD of 1.09 -- after the bias, 35% exact and 84% within a degree. So it is shown as
# a "still climbing?" read with a rolling bias, never a floor and never in the pick until a study says so.
# The bias drifts by season (+0.2 summer, +1.6 October), hence the trailing 30 days. The 5-minute series is
# on EST, which is the climate day itself. Free for personal use; public use is licensed by NYSM.
MANH_URL = ('https://api.nysmesonet.org/data/dynserv/coned/5min/nysm/%s/%s'
            '?stations=MANH&timezone=EST&variables[]=tair@degF')


def manh_read(cfg, day, daily):
    """{'now', 'at', 'max', 'max_at', 'bias', 'n', 'adj', 'rising'} for `day` (New York only), else None."""
    if not cfg['key'].startswith('ny_'):
        return None
    try:
        raw = get(MANH_URL % ((day - datetime.timedelta(days=35)).isoformat(),
                              (day + datetime.timedelta(days=1)).isoformat()), timeout=45).decode('utf-8', 'replace')
    except Exception as e:
        print('manh: unavailable (%s)' % e)
        return None
    from zoneinfo import ZoneInfo
    z = ZoneInfo(cfg.get('tz', 'America/New_York'))
    dst = 1 if datetime.datetime(day.year, day.month, day.day, 12, tzinfo=z).dst() else 0
    per, today = {}, []
    for line in raw.splitlines()[1:]:
        f = line.strip().split(',')
        if len(f) < 3 or not f[2]:
            continue
        try:
            v = float(f[2]); d, hm = f[1].split()[0], f[1].split()[1]
        except (ValueError, IndexError):
            continue
        per[d] = max(per.get(d, -999.0), v)
        if d == day.isoformat():
            today.append((hm, v))
    diffs = [per[d] - daily[d] for d in sorted(per) if d < day.isoformat() and daily.get(d) is not None][-30:]
    if not today:
        return None
    bias = round(statistics.mean(diffs), 2) if len(diffs) >= 10 else None
    def loc(hm):
        h, mi = map(int, hm.split(':'))
        return '%d:%02d' % (h + dst, mi)
    mx = max(today, key=lambda x: (x[1], x[0]))
    now_hm, now_v = today[-1]
    ago = [v for hm, v in today[-4:-2]]   # 15-20 minutes earlier
    return {'now': now_v, 'at': loc(now_hm), 'max': mx[1], 'max_at': loc(mx[0]),
            'bias': bias, 'n': len(diffs),
            'adj': round(mx[1] - bias, 1) if bias is not None else None,
            'rising': bool(ago) and now_v > max(ago) + 0.2}


def twc_portal_history(cfg, day):
    """TWC's hourly series from the keyless settlement portal -> [degF].

    THE KEYED API WENT 401 ON 2026-10-21 (~3 PM), and the key weather.com's own
    page shipped the next day was refused too, with or without weather.com
    headers. The Climate Data Portal (weather.com/kalshi, no key) publishes the
    same station's hourly reports per local calendar day: /kalshi/api/metar,
    weekStart = that week's MONDAY (any other date is a 400). One reading an
    hour, so it stands in for the history only; max7 has no keyless source.
    """
    icao = cfg.get('icao') or ('K' + cfg['station'])
    monday = day - datetime.timedelta(days=day.weekday())
    try:
        j = get_json('https://weather.com/kalshi/api/metar?primary=true&weekStart=%s'
                     % monday.isoformat(), timeout=60)
    except Exception as e:
        print('twc portal history: %s unavailable (%s)' % (icao, e))
        return []
    out = []
    for st in (j or {}).get('stations') or []:
        if st.get('icaoId') != icao:
            continue
        for o in st.get('observations') or []:
            t = o.get('tempF')
            if isinstance(t, (int, float)) and o.get('localDate') == day.isoformat():
                out.append(float(t))
    if out:
        print('twc history: %s from the keyless portal (%d hours)' % (icao, len(out)))
    return out


def twc_today(cfg, day):
    """The settlement feed's own view of today -> {'max','now','hist','max7'}.

    'max' is the figure to use: the history's peak, raised to max7 only when
    max7 is close enough to be a real intra-hour peak rather than a bad
    aggregate. Returns {} when nothing is available -- this is an additional
    floor, never a precondition, and every market must survive it missing.
    """
    icao = cfg.get('icao') or ('K' + cfg['station'])
    cur = {}
    try:
        if not twc_keyed_ok():
            raise RuntimeError('keyed API refused within the last %d h, skipped' % TWC_BACKOFF_H)
        j = get_json('https://api.weather.com/v3/wx/observations/current'
                     '?icaoCode=%s&units=e&language=en-US&format=json&apiKey=%s'
                     % (icao, TWC_KEY), timeout=45)
        if isinstance(j, dict):
            cur = j
    except Exception as e:
        twc_keyed_refused(e)
        print('twc: %s unavailable (%s)' % (icao, e))
    hist = twc_history(cfg, day)
    hmax = max(hist) if hist else None
    m7 = cur.get('temperatureMaxSince7Am')
    m7 = float(m7) if isinstance(m7, (int, float)) else None
    # BEFORE 7 AM THE FIELD IS YESTERDAY'S. "Since 7 AM" has not reset yet, so
    # at 00:56 on 2026-09-06 New York read max7 79 -- the previous afternoon's
    # peak -- with no history for the new day to check it against, and the
    # panel printed 79 as today's TWC reading on a day forecast to reach 75.
    # Nothing to corroborate it with means nothing to use it for.
    if m7 is not None and local_now(cfg).hour < 7:
        m7 = None
    now = cur.get('temperature')
    now = float(now) if isinstance(now, (int, float)) else None

    use = hmax
    if m7 is not None:
        if hmax is None:
            use = m7                      # nothing to check it against
        elif m7 <= hmax + TWC_MAX7_TOL:
            use = max(hmax, m7)
        else:
            print('twc: %s max7 %.0f exceeds its own history %.0f by more than '
                  '%.1f -- dropped' % (icao, m7, hmax, TWC_MAX7_TOL))
    out = {}
    if use is not None:
        out['max'] = use
        # where it came from: the keyed API's max7/history, or (since that went 401 on 2026-10-21) the keyless
        # portal's hourly record -- the panel words the two differently
        out['src'] = 'portal' if (not cur and m7 is None) else 'api'
    if now is not None:
        out['now'] = now
    if hmax is not None:
        out['hist'] = hmax
    if m7 is not None:
        out['max7'] = m7
    return out


# THE STATION'S OWN SIX-HOUR MAXIMUM, WHICH THE HOURLY REPORT THROWS AWAY.
#
# A METAR carries the temperature at :51 and nothing else, so a peak that falls
# between two reports is simply gone from that stream -- 2026-09-05 Central Park
# topped out at 79 at 2:33 PM and the 2:51 report already read 25.0C = 77.0F.
# But the ASOS also computes its own six-hour maximum and appends it as the
# 1sTTT remark group in the observation nearest 00/06/12/18Z. That group is the
# instrument's max over the window, intra-hour peaks included.
#
# Scored against Kalshi's own expiration_value over 322 settled market-days,
# seven cities, reconstructed from these groups alone:
#
#     exact (to the settled whole degree)   98.1%
#     MAE                                   0.12 degF
#     mean error                           -0.06 degF
#
# The mean is NEGATIVE, which is what makes this safe as a floor: it is a
# maximum over a window inside the day, so it cannot structurally exceed the
# day's maximum, and the measurement agrees.
#
# WHY BOTHER WHEN IEM DAILY IS ALSO 96-98% EXACT: because it is independent of
# IEM and lands earlier. The 17:51Z group closes 12-18Z at 1:51 PM local ET, so
# a day that peaks before 2 PM has an exact figure in hand two hours before the
# preliminary climate report. 2026-09-04 is the case: the group read 84.0 at
# 1:51 PM, the exchange settled 84.00, and IEM daily still says 83.0 today --
# settle_corrected has been fixing that day after the fact ever since. This
# catches that class of error while the market is still open.
#
# WINDOW DISCIPLINE. Each group covers the six hours ENDING at its synoptic
# hour, so a group is only usable when that whole window falls inside the local
# climate day (climate_day_start, which starts at 1am LST under DST). In ET that
# admits the 06-12Z, 12-18Z and 18-00Z groups -- 2am to 8pm local -- and drops
# both 00-06Z groups, which straddle midnight and would import the previous
# evening. The uncovered hours are night, which cannot hold a daily maximum.
# THE SETTLING PARTY'S OWN FORECAST, AND THE NWS'S -- LOGGED, NOT USED.
# Kalshi pays on The Weather Company's figure. TWC also publishes a forecast
# for the same station on the same endpoint family, and on 2026-09-06 at
# 3 AM it said 73 for New York while this model's consensus said 75.2 and
# the market leaned 73-74. Whether TWC's forecast is a better predictor of
# TWC's observation than the raw models is exactly the kind of thing that
# cannot be backtested (no archive of either), so both go on the hourly
# trail from today and get judged forward. Nothing here feeds the pick.
NWS_GRID = {}


def twc_forecast(cfg, day):
    """TWC's forecast max for `day` at the market's station -> degF, or None."""
    icao = cfg.get('icao') or ('K' + cfg['station'])
    if not twc_keyed_ok():
        return None
    try:
        j = get_json('https://api.weather.com/v3/wx/forecast/daily/3day?icaoCode=%s'
                     '&units=e&language=en-US&format=json&apiKey=%s' % (icao, TWC_KEY),
                     timeout=30)
    except Exception as e:
        twc_keyed_refused(e)
        print('twc forecast: %s unavailable (%s)' % (icao, e))
        return None
    times = j.get('validTimeLocal') or []
    for i, t in enumerate(times):
        if str(t)[:10] != day.isoformat():
            continue
        # the day part goes null once TWC considers the daytime over; the
        # calendar-day figure stays
        for fld in ('temperatureMax', 'calendarDayTemperatureMax'):
            col = j.get(fld) or []
            if i < len(col) and isinstance(col[i], (int, float)):
                return float(col[i])
    return None


def nws_forecast(cfg, day):
    """The NWS gridpoint forecast max for `day` -> degF, or None."""
    from zoneinfo import ZoneInfo
    try:
        url = NWS_GRID.get(cfg['key'])
        if not url:
            j = get_json('https://api.weather.gov/points/%.4f,%.4f' % (cfg['lat'], cfg['lon']),
                         timeout=30)
            url = NWS_GRID[cfg['key']] = j['properties']['forecastGridData']
        j = get_json(url, timeout=45)
        z = ZoneInfo(cfg.get('tz', 'America/New_York'))
        best = None
        for v in j['properties']['maxTemperature']['values']:
            st, dur = v['validTime'].split('/')
            t = datetime.datetime.fromisoformat(st.replace('Z', '+00:00')).astimezone(z)
            if t.date() != day or v.get('value') is None:
                continue
            m = re.match(r'P(?:(\d+)D)?T?(?:(\d+)H)?', dur)
            hours = (int(m.group(1) or 0) * 24 + int(m.group(2) or 0)) if m else 0
            if best is None or hours > best[0]:
                best = (hours, float(v['value']))
        return round(best[1] * 9.0 / 5.0 + 32.0, 1) if best else None
    except Exception as e:
        print('nws forecast: %s unavailable (%s)' % (cfg['key'], e))
        return None


# THE SETTLEMENT, READ WHERE KALSHI READS IT. weather.com/kalshi is the page
# the rules name, and the page calls a plain JSON route for every station it
# lists (found 2026-09-06 in its own bundle; no key, any user agent):
#
#     /kalshi/api/climate/primary?date=YYYY-MM-DD
#
# One response carries all 37 US stations, each with a status -- no_report,
# preliminary, official -- and the report's max. The official value equalled
# Kalshi's expiration_value on 15 of 15 New York days checked. It is what the
# exchange settles on, hours before the exchange posts the settlement, so it
# scores a day at ~3 AM instead of ~3 PM, and it is the arbiter the panel
# should be showing. One fetch per date per run serves every market.
PORTAL_URL = 'https://weather.com/kalshi/api/climate/primary?date=%s'
_PORTAL = {}
_PORTAL_LOCK = threading.Lock()


def portal_day(cfg, day):
    """The portal's row for this market's station and `day`
    -> {'status', 'max', 'official'} or {} when it has nothing."""
    key = day.isoformat()
    with _PORTAL_LOCK:
        j = _PORTAL.get(key)
        if j is None:
            try:
                j = get_json(PORTAL_URL % key, timeout=30)
            except Exception as e:
                print('portal: %s unavailable (%s)' % (key, e))
                j = {}
            _PORTAL[key] = j
    icao = cfg.get('icao') or ('K' + cfg['station'])
    for r in j.get('results') or []:
        if (r.get('station') or {}).get('icao') == icao:
            d = r.get('data') or {}
            v = d.get('maxTemp')
            return {'status': r.get('status'), 'max': float(v) if isinstance(v, (int, float)) else None,
                    'official': bool(d.get('isOfficial'))}
    return {}


SIX_WINDOW = {}          # per market: [start hour, end hour] of the group that holds six_max
SIX_THROUGH = {}         # per market: local hour (24+ past midnight) the newest group of the day runs to

# THE SETTLEMENT SENSOR'S OWN 5-MINUTE FEED. Central Park has none in public,
# but Las Vegas settles on Harry Reid (KLAS) and Austin on Bergstrom (KAUS):
# FAA airports whose 5-minute observations are on Synoptic, logged by the
# cron worker every five minutes into its public summary. The running maximum
# of those readings since 7 AM is an exact floor on the day's high -- the same
# sensor the climate report is computed from, sampled every five minutes
# instead of every hour (2026-09-06).
OWN5 = {}   # was {'las_high': 'KLAS', 'aus_high': 'KAUS'}; both cities removed 2026-10-22, and New York's sensor has no public 5-minute feed
LEAD_URL = 'https://bluish-void-kalshi-cron.junkyjunkjunkjunkjunk.workers.dev/obs/lead'
_LEAD = []


# PEAK BEHIND US, measured (peak_stats.py, from the one-minute archive): per
# city and local hour, how often the day's high had already happened, plain
# and given the reading had fallen a degree off the running max. Plus the
# mean gap between the true one-minute peak and the best 5-minute sample,
# which is the allowance the settlement sensor's own feed still needs.
_PEAK = []


def peak_stats(cfg):
    if not _PEAK:
        try:
            _PEAK.append(json.load(open(os.path.join(HERE, 'peak_stats.json'))))
        except Exception:
            _PEAK.append(None)
    d = _PEAK[0] or {}
    return (d.get('cities') or {}).get(cfg['key']) or {}


# THE AFTERNOON TABLE (afternoon_stats.py, 2026-09-13): per city, season and
# local hour, with the latest hourly report in hand, how often the official
# maximum ends up 1, 2 or 3 degrees higher -- and the same split by whether the
# last hour was still rising. 612 Central Park days: after 1:51 PM 60% of days
# climb a degree and 35% two; after 2:51 PM 46% / 20%, but 29% / 13% in autumn.
_AFTERNOON = []
_SEASON_WORD = {'DJF': 'winter', 'MAM': 'spring', 'JJA': 'summer', 'SON': 'autumn'}


def climb_now(cfg, day_obs, now):
    """today.climb: the table's row for the report in hand, or None.

    `day_obs` is {hour: that hour's max reading} for today; the row is keyed on
    its latest hour (10-17 local). 'rising' means that hour read above the one
    before it, which is what separates days before 2 PM and nothing after."""
    if not _AFTERNOON:
        try:
            _AFTERNOON.append(json.load(open(os.path.join(HERE, 'afternoon.json'))))
        except Exception:
            _AFTERNOON.append(None)
    d = _AFTERNOON[0] or {}
    city = (d.get('cities') or {}).get(cfg['key']) or {}
    if not day_obs or not city:
        return None
    h = max(day_obs)
    if h < 10 or h > 17:
        return None
    se = {12: 'DJF', 1: 'DJF', 2: 'DJF', 3: 'MAM', 4: 'MAM', 5: 'MAM',
          6: 'JJA', 7: 'JJA', 8: 'JJA', 9: 'SON', 10: 'SON', 11: 'SON'}[now.month]
    bs = city.get('by_season') or {}
    row = (bs.get(se) or {}).get(str(h)) or (bs.get('ALL') or {}).get(str(h))
    if not row:
        return None
    season = se if (bs.get(se) or {}).get(str(h)) else 'ALL'
    rising = (h - 1) in day_obs and day_obs[h] > day_obs[h - 1]
    tr = row.get('rise' if rising else 'flat') or {}
    return {'h': h, 'season': season, 'season_word': _SEASON_WORD.get(season, 'all seasons'),
            'trend': 'rising' if rising else 'flat', 'n': row.get('n'),
            'p0': row.get('p0'), 'p1': row.get('p1'), 'p2': row.get('p2'), 'p3': row.get('p3'),
            'tn': tr.get('n'), 'tp1': tr.get('p1'), 'tp2': tr.get('p2'), 'tp3': tr.get('p3'),
            'run': round(max(day_obs.values()), 2), 'days': city.get('n_days')}


def own5_row(cfg, day):
    """{max7, last, at} from the worker's summary for the settlement sensor."""
    st = OWN5.get(cfg['key'])
    if not st:
        return None
    if not _LEAD:
        try:
            _LEAD.append(get_json(LEAD_URL, timeout=20))
        except Exception as e:
            print('own5: worker summary unavailable (%s)' % e)
            _LEAD.append(None)
    d = _LEAD[0] or {}
    row = (d.get('days') or {}).get('%s|%s' % (cfg['key'], day.isoformat())) or {}
    a = ((row.get('apt5') or {}).get('s') or {}).get(st) or {}
    return a if isinstance(a.get('max7'), (int, float)) else None


def apt_max(cfg, day):
    """The highest 'since 7 AM' reading across the market's 5-minute stations
    that are NOT the settlement sensor (New York's three airports)."""
    if not _LEAD:
        try:
            _LEAD.append(get_json(LEAD_URL, timeout=20))
        except Exception as e:
            print('apt: worker summary unavailable (%s)' % e)
            _LEAD.append(None)
    d = _LEAD[0] or {}
    row = (d.get('days') or {}).get('%s|%s' % (cfg['key'], day.isoformat())) or {}
    best = None
    for st, a in (((row.get('apt5') or {}).get('s') or {}).items()):
        if st == OWN5.get(cfg['key']):
            continue
        v = (a or {}).get('max7')
        if isinstance(v, (int, float)) and (best is None or v > best):
            best = float(v)
    return best


def own5_max(cfg, day):
    st = OWN5.get(cfg['key'])
    if not st:
        return None
    if not _LEAD:
        try:
            _LEAD.append(get_json(LEAD_URL, timeout=20))
        except Exception as e:
            print('own5: worker summary unavailable (%s)' % e)
            _LEAD.append(None)
    d = _LEAD[0] or {}
    row = (d.get('days') or {}).get('%s|%s' % (cfg['key'], day.isoformat())) or {}
    a = ((row.get('apt5') or {}).get('s') or {}).get(st) or {}
    v = a.get('max7')
    return float(v) if isinstance(v, (int, float)) else None


def metar_six_max(cfg, day):
    """The day's max from the ASOS six-hourly groups, or None.

    Own fetch rather than sharing metar_today()'s: that one asks for 12 hours,
    and the 18-00Z group lands in the 23:51Z report, which is outside that
    window for most of the runs in a day.
    """
    from zoneinfo import ZoneInfo
    icao = cfg.get('icao') or ('K' + cfg['station'])
    try:
        j = get_json('https://aviationweather.gov/api/data/metar?ids=%s&format=json&hours=36'
                     % icao, timeout=45)
    except Exception as e:
        print('six-hourly: %s unavailable (%s)' % (icao, e))
        return None
    z = ZoneInfo(cfg.get('tz', 'America/New_York'))
    h0 = climate_day_start(cfg, day)
    lo = datetime.datetime(day.year, day.month, day.day, h0, tzinfo=z)
    hi = (datetime.datetime(day.year, day.month, day.day, 23, 59, tzinfo=z)
          + datetime.timedelta(minutes=1) + (datetime.timedelta(hours=1) if h0 == 1
                                             else datetime.timedelta(0)))
    best = None
    through = None
    SIX_THROUGH.pop(cfg['key'], None)
    for m in (j or []):
        raw = str(m.get('rawOb') or '')
        # A WHOLE TOKEN OF THE REMARKS (2026-09-27). Searched as \b1[01]\d{3}\b over the whole report this also
        # matched the peak wind: "PK WND 10038/0023" (from 100 degrees at 38 knots, Austin 08-29) read as a six-hour
        # maximum of 3.8 C. Harmless as a floor in summer, a false floor of up to 50 F on a winter day with an
        # east wind. The lows' mirror of this bug put Las Vegas at 27 F (kalshi_lows.metar_six_min).
        g = next((re.fullmatch(r'1([01])(\d{3})', t) for t in (raw.split(' RMK ', 1)[1].split() if ' RMK ' in raw else [])
                  if re.fullmatch(r'1[01]\d{3}', t)), None)
        if not g:
            continue
        stamp = next((t for t in raw.split()
                      if len(t) == 7 and t.endswith('Z') and t[:6].isdigit()), None)
        if not stamp:
            continue
        try:
            rep = datetime.datetime(day.year, day.month, int(stamp[0:2]),
                                    int(stamp[2:4]), int(stamp[4:6]),
                                    tzinfo=datetime.timezone.utc)
        except ValueError:
            continue
        # the group is stamped on the :51 report; its window ends at the hour
        end = rep.replace(minute=0, second=0) + (datetime.timedelta(hours=1)
                                                 if rep.minute > 30 else datetime.timedelta(0))
        st = end - datetime.timedelta(hours=6)
        if not (st.astimezone(z) >= lo and end.astimezone(z) <= hi):
            continue
        c = (int(g.group(2)) / 10.0) * (-1 if g.group(1) == '1' else 1)
        f = round(c * 9.0 / 5.0 + 32.0, 2)   # exact; see the hourly reader
        _thr = (end.astimezone(z) - datetime.datetime(day.year, day.month, day.day, tzinfo=z)).total_seconds() / 3600.0
        if through is None or _thr > through:
            through = _thr
        if best is None or f > best:
            best = f
            # the window that carried it, in local hours, so the panel can say
            # "2-8 AM" against "8 AM-2 PM" -- the second is the one that matters
            SIX_WINDOW[cfg['key']] = [st.astimezone(z).hour, end.astimezone(z).hour]
    if through is not None:
        SIX_THROUGH[cfg['key']] = through
    return best


# THE INSTRUMENT THE MARKET ACTUALLY SETTLES ON.
#
# The rules say "according to The Weather Company", and that names the PUBLISHER,
# not a different number. Scored against Kalshi's own expiration_value -- the
# settled temperature, which the exchange publishes -- over 22 days x 2 cities:
#
#     NWS CLI, FINAL      44/44        <-- governs
#     NWS CLI, prelim     37/44
#     IEM daily           41/44
#
# The aggregate is not the proof; the disagreements are. Every day the candidates
# diverged, settlement followed the CLI final:
#
#     New York 2026-09-03   settled 84   CLI final 84   CLI prelim 83   IEM 83.0
#     New York 2026-09-04   settled 84   CLI final 84                   IEM 83.0
#     Chicago  2026-09-04   settled 93   CLI final 93                   IEM 92.0
#
# So TWC's blended fields are irrelevant here. They govern Kalshi's HOURLY
# temperature markets, which are a different product; this reads the climate
# report, which is free, keyless, and the actual settlement instrument.
#
# PUBLICATION: a preliminary run in the afternoon (~4:43 PM ET for New York,
# "VALID TODAY AS OF 0400 PM"), sometimes a morning run as well, and the FINAL
# for the day at roughly 2:30 AM local the next morning.
#
# THE PRELIMINARY IS NOT THE ANSWER, and how wrong it is depends on the city.
# Its window closes at 4 PM local and New York frequently peaks later: 15/22
# there, against 22/22 for Chicago, which peaks earlier in its day. 2026-09-03 is
# the shape of it -- prelim 83 at 2:59 PM, final 84 at 4:58 PM, settled 84. So a
# preliminary is used ONLY as a floor for today, never to score a past day.
CLI_CACHE = os.path.join(HERE, 'cli_cache.json')
# Markets now run in parallel and each one rewrites this file. Without a lock,
# two cities finishing together would each write the copy they loaded and one
# station's reports would vanish until the next run refetched them. The save
# re-reads the file under the lock and merges only its own station in.
CLI_LOCK = threading.Lock()


def _cli_local_time(at, day_iso, tz):
    """A CLI time stamp -> the market's wall clock.

    THE CLIMATE REPORT STAMPS TIMES IN LOCAL *STANDARD* TIME, ALL YEAR. The
    column header says so -- "TIME (LST)" -- and the NWS makes no daylight
    adjustment, so from March to November every time in the product is an hour
    behind the clock everyone is reading.

    This is not cosmetic. On 2026-09-08 New York's preliminary said MAXIMUM 80
    at "126 PM". Taken literally that sits inside the 8 AM-1:51 PM six-hourly
    group, which reported 26.1 C = 78.98 F and therefore appeared to CONTRADICT
    the climate report -- the condition Kalshi names for delaying settlement.
    It was 2:26 PM EDT: outside that window, six minutes after TWC's max7 rose
    to 80, and consistent with every instrument. The whole apparent conflict
    was a timezone error in the panel's favour, which is the dangerous
    direction for one to point.

    (The CLI's day boundary is midnight-to-midnight LST too, i.e. 1 AM to 1 AM
    daylight time. Left alone here: it only matters for an extremum in that
    first hour, and the day key comes from the product's own header.)
    """
    if not at:
        return at
    m = re.match(r'^(\d{1,2}):(\d{2})(AM|PM)$', at)
    if not m:
        return at
    h = int(m.group(1)) % 12 + (12 if m.group(3) == 'PM' else 0)
    try:
        from zoneinfo import ZoneInfo         # imported locally, as elsewhere here
        d = datetime.date.fromisoformat(day_iso)
        off = datetime.datetime(d.year, d.month, d.day, 12,
                                tzinfo=ZoneInfo(tz)).dst()
    except Exception as e:
        print('cli time: %s left as LST (%s)' % (at, e))
        return at
    if not off:
        return at                               # standard time: already local
    t = datetime.datetime(d.year, d.month, d.day, h, int(m.group(2))) + off
    return '%d:%02d%s' % ((t.hour % 12) or 12, t.minute,
                          'AM' if t.hour < 12 else 'PM')


def _cli_parse(text):
    """One CLI product -> {'day','max','final'} or None.

    THREE THINGS THAT BREAK A NAIVE PARSER, all found live before this shipped:
      * "MM" means MISSING, not a number. Miami's 4pm run on 2026-09-05 carried
        `MAXIMUM MM MM` -- reading that as present would poison the record.
      * FINAL is the ABSENCE of a valid-as-of line, not the presence of some
        phrase. Denver says "VALID AS OF 0600 AM LOCAL TIME" where New York says
        "VALID TODAY AS OF 0400 PM" -- matching on "VALID TODAY" called Denver's
        6:30am partial a final and would have recorded an overnight 73 as the
        day's high against an actual 92.
      * offices issue two or three products a day, so a version index is not a
        day index.
    """
    d = re.search(r'SUMMARY FOR\s+(\w+)\s+(\d+)\s+(\d{4})', text)
    if not d:
        return None
    try:
        day = datetime.datetime.strptime(
            '%s %s %s' % (d.group(1)[:3], d.group(2), d.group(3)), '%b %d %Y').date()
    except ValueError:
        return None
    # the first MAXIMUM after the temperature block, so PRECIPITATION's own
    # columns and the record/normal values cannot be mistaken for it
    seg = text.split('TEMPERATURE', 1)
    if len(seg) < 2:
        return None
    # A RECORD HIGH IS FLAGGED "103R" (2026-09-13). The flag sits on the number
    # with no space, and a pattern that wanted whitespace right after the digits
    # matched nothing -- so every product carrying a record was silently
    # dropped: Austin 09-10 (100R) and 09-11 (103R), Las Vegas 110R and 111R,
    # both the 5 PM preliminary and the final each time. Austin's panel led
    # with the 7 AM report's 81 all of 09-11 against a 103 settlement, and the
    # day never had a parsed final. Heat-wave days are exactly the ones that
    # set records, so this bit the days that mattered most.
    m = re.search(r'MAXIMUM\s+(MM|-?\d+)[A-Z*]?\s+(\d{1,2}:?\d{2}\s*(?:AM|PM))?', seg[1])
    if not m:
        return None
    val = None if m.group(1) == 'MM' else float(m.group(1))
    at = (m.group(2) or '').replace(' ', '')
    if at and ':' not in at:                    # "233PM" -> "2:33PM"
        at = at[:-4].lstrip('0') + ':' + at[-4:-2] + at[-2:]
    # the WMO header's DDHHMM decides WHICH final came first, and that is the
    # whole ballgame -- see cli_read()
    w = re.search(r'CDUS\d+\s+\w+\s+(\d{6})', text)
    # "VALID TODAY AS OF 0400 PM LOCAL TIME": the wall clock (New York's is issued at 4:39 PM daylight time),
    # unlike the LST column the time of the maximum sits in. What the figure is a maximum THROUGH.
    asof = None
    v = re.search(r'VALID.{0,12}AS OF\s+(\d{1,2}):?(\d{2})\s*(AM|PM)', text)
    if v:
        asof = int(v.group(1)) % 12 + (12 if v.group(3) == 'PM' else 0) + int(v.group(2)) / 60.0
    return {'day': day.isoformat(), 'max': val, 'issued': w.group(1) if w else None,
            'at': at or None, 'asof': asof,
            'final': not re.search(r'VALID.{0,12}AS OF', text)}


def cli_fast(cfg, limit=3):
    """The newest CLI products straight off the NOAAPort ingest, parsed.

    THE POINT IS LATENCY, NOT CONTENT. forecast.weather.gov is a CMS in front
    of the product; Iowa State takes the same bytes off LDM within seconds of
    transmission. On 2026-09-08 New York's 4 PM preliminary carried WMO stamp
    082034 and the market had already repriced at 20:17Z -- so the CMS was
    never the leak, but it is still the slowest link we control, and on a day
    the day-decided flag flips a few minutes early it is a few minutes of
    exposure removed.

    One URL shape covers every market: the PIL is cfg['cli'] (CLINYC, CLIMDW,
    CLIMIA, CLIAUS, CLIDEN, CLILAX, CLIPHL -- all verified present). Products
    come back newest-first, concatenated, each starting on its WMO header line.
    Returns [] on any failure: this is a fast path, never a precondition.
    """
    pil = cfg.get('cli')
    if not pil:
        return []
    try:
        raw = get('https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py'
                  '?pil=%s&limit=%d&fmt=text' % (pil, limit),
                  timeout=30).decode('utf-8', 'replace')
    except Exception as e:
        print('cli fast: %s unavailable (%s)' % (pil, e))
        return []
    out = []
    # split on the WMO header so each product is parsed on its own, exactly as
    # the versioned CMS pages are
    parts = re.split(r'(?m)^(?=CDUS\d+ K[A-Z]{3} \d{6}\s*$)', raw)
    for part in parts:
        if not part.strip():
            continue
        try:
            q = _cli_parse(part)
        except Exception:
            continue
        if q and q.get('max') is not None:
            q['at'] = _cli_local_time(q.get('at'), q['day'],
                                      cfg.get('tz', 'America/New_York'))
            out.append(q)
    return out


def cli_read(cfg, deep=False):
    """{'YYYY-MM-DD': {'max': degF, 'final': bool}} for this market's station.

    Cached on disk and topped up a few versions at a time: the products are
    immutable once issued, and refetching forty of them per city per run would
    add minutes to a job that runs every quarter hour. `deep` backfills.
    """
    wfo = cfg.get('wfo')
    if not wfo:
        return {}
    try:
        with open(CLI_CACHE) as fh:
            cache = json.load(fh)
        if not isinstance(cache, dict):
            cache = {}
    except Exception:
        cache = {}
    mine = cache.setdefault(cfg['cli'], {})
    # a station with little history gets the deep pass once; after that the two
    # or three newest products are all that can have appeared since last run
    n = 40 if (deep or len(mine) < 10) else 4
    fresh = 0
    # THE FAST CHANNEL FIRST. Same products, same merge rule below -- it just
    # arrives off LDM instead of through a CMS. Never a precondition: an empty
    # list simply falls through to the versioned pages.
    # twelve, not three: one request either way, and it puts the newest four
    # days' products in hand even when the versioned pages throttle under
    # three markets fetching at once (the finals for 09-09/09-10 went missing
    # from a shallow run on 2026-09-13 while a deep one had all of them)
    _pending = list(cli_fast(cfg, limit=12))
    for v in range(0, n + 1):
        if v == 0:
            if not _pending:
                continue
            _batch = _pending
        else:
            try:
                h = get('https://forecast.weather.gov/product.php?site=%s&issuedby=%s'
                        '&product=CLI&format=CI&version=%d&glossary=0'
                        % (wfo, cfg['cli'][3:], v), timeout=45).decode('utf-8', 'replace')
            except Exception:
                break
            m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
            if not m:
                break
            q = _cli_parse(re.sub(r'<[^>]*>', '', m.group(1)))
            if q and q['max'] is not None:
                q['at'] = _cli_local_time(q.get('at'), q['day'],
                                          cfg.get('tz', 'America/New_York'))
            _batch = [q] if (q and q['max'] is not None) else []
        for p in _batch:
            old = mine.get(p['day'])
            # KEEP THE *FIRST* NON-PRELIMINARY REPORT, NOT THE NEWEST ONE.
        #
        # Kalshi settles on "the first official non-preliminary report" and
        # explicitly ignores later revisions. The NWS does revise, sometimes
        # within the hour, and when it does the exchange does NOT follow.
        #
        # Miami 2026-08-29 is the case and it cost a wrong conclusion before it
        # was found. Two finals for that day:
        #
        #     04:24 AM Aug 30   MAXIMUM 90 at 3:25 PM   <-- the exchange paid 90
        #     05:10 AM Aug 30   MAXIMUM 85 at 5:11 AM   <-- corrected, 46 min later
        #
        # Every instrument agrees the true value was 85 -- the corrected report
        # even moves the time of the max from an afternoon 3:25 PM to an
        # early-morning 5:11 AM, which is what the METARs show on a day with
        # 0.62in of rain. It does not matter. The rulebook settles on the first
        # one, so THAT is the quantity this model has to predict, and a record
        # holding 85 would be scoring against a number the exchange never used.
        #
        # Versions come back newest-first, so an older product is seen later;
        # the issuance stamp is compared rather than trusting iteration order,
        # because an incremental run only fetches the newest few.
            better = old is None
            # THE SAME PRODUCT, RE-PARSED, REFRESHES ITS OWN FIELDS. Without
            # this a cached row is frozen at whatever the parser understood the
            # first time it was read: 2026-09-08's preliminary was stored with
            # at='1:26PM' before _cli_local_time() existed, and no later run
            # would ever correct it, because a preliminary never beats itself
            # under the rules below. Same issuance stamp = same immutable
            # product, so taking the newer parse is always right.
            if not better and old is not None and old.get('issued') and old.get('issued') == p.get('issued'):
                better = True
            if not better and p['final'] and not old.get('final'):
                better = True                   # any final beats a preliminary
            elif not better and p['final'] and old.get('final'):
                oi, ni = old.get('issued'), p.get('issued')
                better = bool(oi and ni and ni < oi)  # an EARLIER final wins
            elif not better and not p['final'] and not old.get('final'):
                # PRELIMINARIES ARE RUNNING MAXIMA. An office issues several a
                # day (Austin: 7 AM, 4 PM, 5 PM), each carrying the day so far,
                # so the NEWEST is the most complete one. Newest-first iteration
                # used to be the only thing choosing it; a cache that persists
                # between runs kept whichever preliminary it saw first, which
                # for a 7 AM product is the overnight reading.
                oi, ni = old.get('issued'), p.get('issued')
                better = bool(oi and ni and ni > oi) or (
                    not (oi and ni) and p['max'] > (old.get('max') or -999.0))
            if better:
                mine[p['day']] = {'max': p['max'], 'final': p['final'],
                                  'issued': p.get('issued'), 'at': p.get('at'), 'asof': p.get('asof')}
                fresh += 1
    if fresh:
        try:
            with CLI_LOCK:
                try:
                    with open(CLI_CACHE) as fh:
                        disk = json.load(fh)
                    if not isinstance(disk, dict):
                        disk = {}
                except Exception:
                    disk = {}
                disk[cfg['cli']] = mine
                with open(CLI_CACHE, 'w') as fh:
                    json.dump(disk, fh, indent=0, sort_keys=True)
        except Exception as e:
            print('cli cache not written (%s)' % e)
    return mine


def obs_hourly_range(cfg, start, end, sink=None):
    """Hourly obs -> {'YYYY-MM-DD': {hour: degF}}, for historic running maxima.

    Each hour holds that hour's MAXIMUM, which is what a running peak needs. The
    latest actual reading is a different thing -- it is the temperature right
    now, which can sit a degree under the hour it belongs to -- so a caller can
    pass `sink` to also receive the final row as (timestamp, degF)."""
    u = ('https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=%s'
         '&data=tmpf&year1=%d&month1=%d&day1=%d&year2=%d&month2=%d&day2=%d'
         '&tz=%s&format=onlycomma&missing=empty&trace=empty'
         % (cfg['station'], start.year, start.month, start.day,
            end.year, end.month, end.day,
            urllib.parse.quote(cfg.get('tz', 'America/New_York'))))
    out = collections.defaultdict(dict)
    last = None
    for r in csv.DictReader(io.StringIO(get(u, timeout=180).decode())):
        if r.get('tmpf'):
            d, hh = r['valid'][:10], int(r['valid'][11:13])
            out[d][hh] = max(out[d].get(hh, -99.0), float(r['tmpf']))
            last = (r['valid'], float(r['tmpf']))
    if sink is not None and last:
        sink.append(last)
    return out


# ------------------------------------------------------------- forecast ----
_OFC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_cache')


def _archive_json(u, fresh_s=6 * 3600, stale_s=72 * 3600, cache_dir=None, tag='', what='forecast archive'):
    import hashlib
    path = os.path.join(cache_dir or _OFC_DIR, 'ofc_' + hashlib.sha1((u + tag).encode()).hexdigest()[:16] + '.json')
    have = None
    try:
        with open(path) as f:
            have = json.load(f)
    except Exception:
        pass
    age = time.time() - have['at'] if have else None
    if have and age < fresh_s:
        return have['j']
    try:
        j = get_json(u, timeout=40)
        try:
            os.makedirs(cache_dir or _OFC_DIR, exist_ok=True)
            with open(path + '.tmp', 'w') as f:
                json.dump({'at': time.time(), 'j': j}, f)
            os.replace(path + '.tmp', path)
        except Exception:
            pass
        return j
    except Exception as e:
        if have and age < stale_s:
            print('%s refused (%s); using the copy from %s ago'
                  % (what, str(e)[:60], ('%.0f min' % (age / 60)) if age < 5400 else ('%.1f h' % (age / 3600))))
            return have['j']
        raise


# THE LIVE RUN, KEPT TOO (2026-11-18). Today's hours come only from the live forecast call, and from 11-12 Open-Meteo
# refused it (HTTP 429, or a timeout) on 16-27% of the five-minute bakes -- 234 of 2,835 trail rows 11-07..11-18, none
# before 11-12 -- each of them a bake with no model for today (first a floor-only call, since 11-18 a bake that writes
# nothing). The models behind it change hourly at most, so the answer is kept in _kalshi/_cache_live (carried between
# runs by the workflow's quarter-hour cache) and reused for 13 minutes: one live call a quarter hour instead of three,
# shared by the high and the low. When the host refuses, a copy up to 90 minutes old stands in, so the noon lock has
# its models; past that the no-model guard in _run_market still holds the last bake.
_LIVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_cache_live')


def _live_json(u, tag='', fresh_s=13 * 60, stale_s=90 * 60):
    return _archive_json(u, fresh_s=fresh_s, stale_s=stale_s, cache_dir=_LIVE_DIR, tag=tag, what='live run')


def forecast_runs(cfg, past_days, model=None, today=None):
    """Hourly forecast per day -> {'YYYY-MM-DD': {hour: degF}}.

    USE THE FRESHEST RUN AVAILABLE.  This used to read `temperature_2m_previous_day1`
    -- the run issued ~24 h earlier -- purely because that was the product with a
    long archive to calibrate against. That was a full day of model lead thrown
    away, and it was the single largest thing holding the odds down. Measured on
    600 matched days, same pipeline, only the product swapped:

        hour    day-ahead            same-day run
        08:00   43%  MAE 1.52        56%  MAE 1.00
        12:00   50%  MAE 1.28        58%  MAE 0.91     <- the noon lock
        16:00   51%  MAE 0.90        55%  MAE 0.73

    History comes from the historical-forecast archive and today from the live
    forecast API; the two were verified to return identical values for the same
    day, and they carry real forecast error (86.9 against an actual 84 on
    2026-09-04), so this is a forecast and not hindsight.

    ONE REQUEST, ALL MODELS.  `&models=a,b,c` returns a column per model
    (`temperature_2m_gfs_seamless` and so on), so six models cost one call
    rather than six. This mattered: the job ran in ~70s on a laptop and timed
    out at 15 minutes on a GitHub runner doing identical work, because 13
    Open-Meteo calls per market times seven markets is 91 requests from a
    datacentre IP. Batched it is three.

    Pass `models` as a list to get {model: {date: {hour: degF}}}; the old
    single-model form still works and returns just {date: {hour: degF}}.
    """
    many = isinstance(model, (list, tuple))
    mods = list(model) if many else ([model] if model else [])
    tz = urllib.parse.quote(cfg.get('tz', 'America/New_York'))
    mq = ('&models=' + ','.join(mods)) if mods else ''
    out = {m: collections.defaultdict(dict) for m in mods} if many \
        else collections.defaultdict(dict)

    def absorb(h):
        for m in (mods if many else [None]):
            # a single-model request labels the column plainly; a multi-model
            # one suffixes it with the model name
            col = h.get('temperature_2m_' + m) if (many and m) else h.get('temperature_2m')
            if col is None:
                continue
            tgt = out[m] if many else out
            for t, v in zip(h['time'], col):
                if v is not None:
                    tgt[t[:10]][int(t[11:13])] = v

    if today is None:
        today = local_now(cfg).date()
    start = today - datetime.timedelta(days=past_days)
    u = ('https://historical-forecast-api.open-meteo.com/v1/forecast'
         '?latitude=%.4f&longitude=%.4f&start_date=%s&end_date=%s&hourly=temperature_2m'
         '&temperature_unit=fahrenheit&timezone=%s'
         % (cfg['lat'], cfg['lon'], start.isoformat(),
            (today - datetime.timedelta(days=1)).isoformat(), tz) + mq)
    # 40 s, not 180: on the runner these sockets hang and then succeed at once on
    # retry (13:35Z run: 183 s and 215 s on three cities). The timeout is the cost.
    # THE ARCHIVE, KEPT (2026-11-15). This request is weeks of six models, which Open-Meteo bills as dozens of calls,
    # and the five-minute bake made it 288 times a day for data that changes once a day: the free daily limit ran out by
    # afternoon and every later run met 429s (10 runs killed on 11-15). A copy is kept in _kalshi/_cache (carried between
    # runs by the workflow's cache) and reused for 6 hours; when the host refuses, a copy up to 3 days old stands in.
    absorb(_archive_json(u)['hourly'])
    # today comes from the live run, which is fresher than anything archived
    # two days: today drives the live call, tomorrow drives the plan
    u2 = ('https://api.open-meteo.com/v1/forecast?latitude=%.4f&longitude=%.4f'
          '&hourly=temperature_2m&forecast_days=2&temperature_unit=fahrenheit'
          '&timezone=%s' % (cfg['lat'], cfg['lon'], tz) + mq)
    try:
        absorb(_live_json(u2)['hourly'])
    except Exception as e:
        print('live run unavailable (%s); today falls back to archive' % e)
    return out


def fresh_runs(cfg, hour):
    """The DAY-AHEAD runs for today -> {model: peak degF over remaining hours}.

    The roles are now the other way round. The forecast runs on the freshest
    available run (see forecast_runs); this records what the day-old run said,
    so the comparison keeps being measured on live data rather than resting on
    the backtest. The archive says the switch is worth ~21 points of bracket
    accuracy, which is a big enough claim to keep checking.
    """
    u = ('https://previous-runs-api.open-meteo.com/v1/forecast?latitude=%.4f&longitude=%.4f'
         '&hourly=temperature_2m_previous_day1&past_days=1&forecast_days=1'
         '&temperature_unit=fahrenheit&timezone=%s&models=%s'
         % (cfg['lat'], cfg['lon'],
            urllib.parse.quote(cfg.get('tz', 'America/New_York')), ','.join(models_for(cfg))))
    # 30 s, not 90. On the runner this call hangs outright and then succeeds
    # at once on retry: the 2026-09-06 06:58Z log shows "open-meteo.com 93s/3
    # +1retry" on nine of twenty cities and 186s on two -- every one of them
    # exactly the 90 s timeout plus the backoff, never a slow answer. A hung
    # socket costs whatever the timeout is, so the timeout is the cost.
    # kept for three hours a day (2026-11-18): yesterday's run for today does not change, and this was a third
    # six-model call on every bake. Tagged with the date so a copy never answers for another day.
    today = local_now(cfg).date().isoformat()
    h = _live_json(u, tag='#' + today, fresh_s=3 * 3600, stale_s=20 * 3600)['hourly']
    out = {}
    for m in models_for(cfg):
        key = 'temperature_2m_previous_day1_' + m
        col = h.get(key) or h.get('temperature_2m_previous_day1') or []
        v = [x for i, x in enumerate(col)
             if x is not None and h['time'][i][:10] == today
             and int(h['time'][i][11:13]) >= hour]
        if v:
            out[m] = round(max(v), 2)
    return out


# SKILL WEIGHTS, MEASURED 2026-09-06 ON 1,330 SETTLED CITY-DAYS (20 cities).
# The equal-weight consensus was kept after a 68-day NYC test called
# inverse-MAE weighting a wash. Twenty cities say otherwise, and at every hour:
#
#     local hour            6h     9h    12h    14h    16h    18h
#     equal weights, hit%  59.5   59.6   63.8   69.3   72.8   79.2
#     1/MAE^2 weights      61.8   61.9   66.1   72.0   74.5   79.4
#     MAE  equal / skill   0.99/0.90     0.91/0.84   0.65/0.61
#     Brier equal / skill  .529/.491     .493/.458   .395/.382
#
# Walk-forward by construction (the window is the same trailing one the bias
# uses), and the same gain shows with power 1, 2 or 4 and windows of 21-45
# days, so it is not a knife-edge. Why it works: in the Open-Meteo archive
# NBM and ECMWF are poor at station level (alone: 40% and 44% at 9h, against
# GFS's 62%), and an equal mean lets them pull. The weights find that per
# city, per month, without naming a model. Also found on the way: the
# archive's ncep_hrrr_conus column is GFS (identical on 2,240/2,240
# city-days), so "six models" was five with GFS counted twice -- which is why
# dropping HRRR *loses* 2 points. Left in; the weights make it harmless.
SKILL_POWER = 2
SKILL_MAE_FLOOR = 0.3         # degF; below this a model's weight stops growing


# HOW LONG THE BIAS REMEMBERS. A flat 30-day mean was fitted on 67 summer
# days. On 539 New York days from January 2025 (hourly obs, floor included,
# walk-forward) a shorter memory wins at every hour and in every season:
#
#     9 AM, 539 days     MAE    within 1F   Brier
#     flat 30 days       0.929    64.2%     .559
#     flat 21 days       0.920    67.7%     .555
#     flat 10 days       0.903    65.1%     .552
#     EWMA half-life 7   0.906    67.2%     .551   (spring +4, summer +4.4,
#                                                   autumn +1, winter level)
#     EWMA half-life 4..10 all within noise of 7; 14 is back to the flat 30.
#
# The model's error drifts with the regime on a scale of a week or two, and a
# month-long mean averages across regimes. An exponential window keeps the
# whole 90 days for stability but lets the last fortnight dominate.
BIAS_SPAN = 90                # days an EWMA bias looks back


DROP_WIN = 45                 # days of bias-corrected MAE that rank the runs for drop_worst


def biases_factory(fcm, daily, skill=True, half_life=None, drop_worst=0):
    """-> f(prior_days) giving each model's bias (peak - actual) over them,
    plus its skill weight under '__w__' (see SKILL_POWER above). With
    skill=False every weight is 1 -- the plain mean, which New York keeps.
    With half_life set, the bias is an exponentially weighted mean over the
    last BIAS_SPAN days ending at the last prior day, instead of a flat mean
    over `prior`. With drop_worst set, '__mae__' carries each run's flat
    bias-corrected MAE over the last DROP_WIN days and '__drop__' the count,
    and point_forecast leaves that many of the worst runs out of the mean."""
    any_fc = fcm[sorted(fcm)[0]] if fcm else {}
    all_keys = sorted(k for k in any_fc if k in daily and len(any_fc[k]) >= 20)

    def f(prior):
        out, w, mae_of = {}, {}, {}
        if half_life and prior:
            last = max(prior)
            span = [k for k in all_keys if k <= last][-BIAS_SPAN:]
            lam = 0.5 ** (1.0 / half_life)
            for m, fc in fcm.items():
                pts = [(max(fc[k].values()) - daily[k], lam ** j)
                       for j, k in enumerate(reversed(span))
                       if k in fc and len(fc[k]) >= 20]
                if len(pts) < BIAS_MIN:
                    out[m] = None
                    continue
                ws = sum(wt for _, wt in pts)
                out[m] = sum(e * wt for e, wt in pts) / ws
                if skill:
                    mae = sum(abs(e) * wt for e, wt in pts) / ws
                    w[m] = 1.0 / max(mae, SKILL_MAE_FLOOR) ** SKILL_POWER
                # pts is newest first: a flat window of the bias-corrected error
                mae_of[m] = statistics.mean(abs(e - out[m]) for e, _ in pts[:DROP_WIN])
            out['__w__'] = w
            out['__mae__'] = mae_of
            out['__drop__'] = drop_worst
            return out
        for m, fc in fcm.items():
            e = [max(fc[p].values()) - daily[p]
                 for p in prior if p in fc and p in daily and len(fc[p]) >= 20]
            out[m] = statistics.mean(e) if len(e) >= BIAS_MIN else None
            if out[m] is not None and skill:
                mae = statistics.mean(abs(x) for x in e)
                w[m] = 1.0 / max(mae, SKILL_MAE_FLOOR) ** SKILL_POWER
            if out[m] is not None:
                mae_of[m] = statistics.mean(abs(x - out[m]) for x in e[-DROP_WIN:])
        out['__w__'] = w
        out['__mae__'] = mae_of
        out['__drop__'] = drop_worst
        return out
    return f


def rolling_bias(fc, daily, today_key):
    """mean(forecast peak - actual) over prior scored days. None if too few."""
    keys = sorted(k for k in fc if k < today_key)[-BIAS_K:]
    errs = []
    for k in keys:
        if len(fc[k]) < 20:
            continue
        a = daily.get(k)
        if a is None:
            continue
        errs.append(max(fc[k].values()) - a)
    if len(errs) < BIAS_MIN:
        return None, len(errs)
    return statistics.mean(errs), len(errs)


def point_forecast(fcm, biases, key, hour, yday):
    """Consensus of the models' bias-corrected peaks, with warm-ups damped.

    The single strongest usable predictor of a bust is how big a day-to-day
    RISE the run is calling for: on days forecast to climb more than 4 degF
    above yesterday the error runs MAE 2.68 / bias +1.43, against 1.26-1.96
    elsewhere (r = +0.22 with |error|, beating cloud, rain and wind at
    0.05-0.18). The model overdoes warm advection, so a quarter of the
    forecast rise is taken back. Damping 0.15-0.40 all help, so this is not a
    knife-edge: at 0.25, MAE 1.83 -> 1.66, bias +0.78 -> +0.20, brackets
    37/68 -> 39/68, Brier 0.591 -> 0.559.
    """
    vals, ws, names = [], [], []
    wt = biases.get('__w__') or {}
    for m, fc in fcm.items():
        day = fc.get(key)
        if not day or biases.get(m) is None:
            continue
        rest = [v for h, v in day.items() if h >= hour]
        if rest:
            vals.append(max(rest) - biases[m])
            ws.append(wt.get(m, 1.0))
            names.append(m)
    if not vals:
        return None
    # drop_worst: leave out the runs with the worst trailing MAE, as long as
    # at least three remain (see the New York entry in MARKETS)
    drop = int(biases.get('__drop__') or 0)
    mae_of = biases.get('__mae__') or {}
    if drop > 0 and len(vals) - drop >= 3 and all(m in mae_of for m in names):
        worst = set(sorted(names, key=lambda m: mae_of[m])[-drop:])
        keep = [i for i, m in enumerate(names) if m not in worst]
        vals = [vals[i] for i in keep]
        ws = [ws[i] for i in keep]
    # skill-weighted, not equal: see biases_factory
    p = sum(v * w for v, w in zip(vals, ws)) / sum(ws)
    if yday is not None:
        p -= SWING_DAMP * max(0.0, p - yday)
    # the models' known lean for this morning's wind (see wind_corr); 0 unless the market has it on
    p -= wind_corr(key)
    return p


# THE MORNING WIND REGIME (2026-09-25; wind_regime.py has the measurement). The models' peak runs cold
# when the morning wind comes off the water from the NE-E (-0.33 degF over 231 New York days, the same in
# 2024, 2025 and 2026) and warm when it comes off the land from the W-NW (+0.4 to +0.65). The EWMA bias cannot
# see it: it averages a week, and the regime flips day to day. wind_regime.py fits the lean per sector
# nightly and writes, for every past day, the correction that day would have had from EARLIER days only
# (by_day) -- so the backfill, the residual spread and the tuner's replays carry no future information --
# plus today's table. Today's sector comes from the airport's 8-11 AM wind, vector-averaged; before 8 AM
# there is none and nothing is applied, and before 11 the window is partial (the replays use the full one,
# which flatters their pre-noon hours slightly; the noon lock, which the tuner scores, is exact).
# Applied only where cfg['wind_regime'] is on -- a tuner knob, so it ships only past the guardrails.
_WR = {'doc': None, 'at': 0.0}
_WR_TODAY = {}


def _wr_doc():
    if _WR['doc'] is None or time.time() - _WR['at'] > 3600:
        try:
            _WR['doc'] = json.load(open(os.path.join(HERE, 'wind_regime.json')))
        except Exception:
            _WR['doc'] = {}
        _WR['at'] = time.time()
    return _WR['doc']


def morning_wind_sector(cfg, day_iso, station):
    """The airport's 8-11 AM local wind today -> sector name ('NE', 'calm', ...) or None. Cached 10 min."""
    ck = (station, day_iso)
    hit = _WR_TODAY.get(ck)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    d0 = datetime.date.fromisoformat(day_iso); d1 = d0 + datetime.timedelta(days=1)
    tz = urllib.parse.quote(cfg.get('tz', 'America/New_York'))
    sec = None
    try:
        txt = get('https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=%s&data=drct&data=sknt'
                  '&year1=%d&month1=%d&day1=%d&year2=%d&month2=%d&day2=%d&tz=%s&format=onlycomma&latlon=no&elev=no'
                  '&missing=M&trace=T&direct=no&report_type=3'
                  % (station, d0.year, d0.month, d0.day, d1.year, d1.month, d1.day, tz), timeout=30)
        if isinstance(txt, bytes):
            txt = txt.decode('utf-8', 'replace')
        pairs = []
        for r in csv.DictReader(io.StringIO(txt)):
            v = r.get('valid') or ''
            if v[:10] == day_iso and 8 <= int(v[11:13]) <= 11 and r.get('drct') not in (None, 'M', '') and r.get('sknt') not in (None, 'M', ''):
                pairs.append((float(r['drct']), float(r['sknt'])))
        if pairs:
            u = sum(-k * math.sin(math.radians(a)) for a, k in pairs); w = sum(-k * math.cos(math.radians(a)) for a, k in pairs)
            deg, kt = (math.degrees(math.atan2(-u, -w)) + 360) % 360, math.hypot(u, w) / len(pairs)
            sec = 'calm' if kt < 4 else ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][int(((deg + 22.5) % 360) // 45)]
    except Exception as e:
        print('morning wind %s unavailable (%s)' % (station, e))
    _WR_TODAY[ck] = (time.time(), sec)
    return sec


def wind_corr(key):
    """degF to subtract from the point forecast for date `key` (a lean of -0.34 raises it by 0.34)"""
    cfg = getattr(_TL, 'cfg', None)
    if not cfg or not cfg.get('wind_regime'):
        return 0.0
    r = _wr_doc().get(cfg['key'])
    if not r:
        return 0.0
    bd = (r.get('by_day') or {}).get(key)
    if bd:
        return float(bd.get('c') or 0.0)
    if key == local_now(cfg).date().isoformat() and r.get('wind_station'):
        s = morning_wind_sector(cfg, key, r['wind_station'])
        if s:
            return float((r.get('table') or {}).get(s, 0.0))
    return 0.0


def residuals(fcm, biases_of, daily, obh, hour, today_key, h0_of):
    """Replay the model on past days at `hour` -> [(date, pred - actual)].

    This is what the spread is measured from, so it is recomputed every run and
    tracks the season on its own.  Historic floors come from the hourly stream
    plus HOURLY_PEAK_OFFSET, since that stream reads low against the daily max
    the model is actually scored on.
    """
    any_fc = fcm[sorted(fcm)[0]]
    keys = sorted(k for k in any_fc if k < today_key and k in daily
                  and len(any_fc[k]) >= 20 and len(obh.get(k, {})) >= 18)
    out = []
    for i, k in enumerate(keys):
        prior = keys[max(0, i - BIAS_K):i]
        if len(prior) < BIAS_MIN:
            continue
        b = biases_of(prior)
        yk = (datetime.date(*map(int, k.split('-')))
              - datetime.timedelta(days=1)).isoformat()
        p = point_forecast(fcm, b, k, hour, daily.get(yk))
        if p is None:
            continue
        run = running_max(obh, k, hour, h0_of(k))
        floor = run + HOURLY_PEAK_OFFSET if run is not None else -99.0
        # record WHICH regime the day was in: once the observed high exceeds the
        # forecast, the only question left is how much further it can climb, and
        # that is a far tighter distribution than a day still being forecast
        out.append((k, max(floor, p) - daily[k], floor >= p))
    return out


def spread(res, hour, binding=None):
    """Spread of the recent residuals, conditioned on the regime.

    Measured over 174 days, the two regimes are nothing alike: with the floor
    binding the spread runs ~0.75 degF at any afternoon hour, without it 1.5-2.5.
    Blending them overstates the uncertainty on exactly the days the answer is
    already known -- which invents value in brackets the day has walked past --
    and understates it on the days still genuinely open.
    """
    pool = res
    if binding is not None:
        same = [r for r in res if len(r) > 2 and r[2] == binding]
        if len(same) >= 20:
            pool = same
    v = [r[1] for r in pool[-RESID_M:]]
    if len(v) < 20:
        return SD_FALLBACK.get(hour, 3.06 if hour < 8 else 0.89) * SD_MULT, len(v)
    return max(statistics.stdev(v) * SD_MULT, SD_FLOOR), len(v)


# ---------------------------------------------------------- probability ----
def _phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


_DAYAHEAD = []


def dayahead_court(cfg):
    """dayahead.json's row for this city, or None (see dayahead_study.py)."""
    if not _DAYAHEAD:
        try:
            _DAYAHEAD.append(json.load(open(os.path.join(HERE, 'dayahead.json'))))
        except Exception:
            _DAYAHEAD.append(None)
    d = _DAYAHEAD[0] or {}
    c = (d.get('cities') or {}).get(cfg['key'])
    if not c or (c.get('n') or 0) < DAYAHEAD_MIN_N or not c.get('resid') or not c.get('bias'):
        return None
    return c


def dayahead_distribution(rows, pred, court):
    """P(bracket) for tomorrow from the court's residual list: each residual
    is a small normal (DAYAHEAD_KERNEL) around pred + r, averaged. Keeps the
    peaked centre and the fat tails a single normal cannot hold at once."""
    k = DAYAHEAD_KERNEL
    ps = []
    for r in rows:
        lo = (r['lo'] - 0.5) if r['lo'] is not None else -1e9
        hi = (r['hi'] + 0.5) if r['hi'] is not None else 1e9
        ps.append(max(0.0, statistics.mean(_phi((hi - pred - e) / k) - _phi((lo - pred - e) / k)
                                           for e in court['resid'])))
    s = sum(ps) or 1.0
    return [p / s for p in ps]


_KERNEL = []


def kernel_court(cfg):
    """kernel.json's row for this city when the study ruled for the kernel
    (kernel_study.py, nightly): {'use', 'k', 'pool', ...}, else None.

    Per city, because the court split: on ~535 noon days the kernel beats the
    normal in New York (ladder Brier .531 -> .489, and the 20-35% cells land
    28-30% instead of 35%), loses in Las Vegas (.364 -> .374, residuals there
    are already normal) and is a wash in Austin. The study decides, not a
    constant."""
    if not _KERNEL:
        try:
            _KERNEL.append(json.load(open(os.path.join(HERE, 'kernel.json'))))
        except Exception:
            _KERNEL.append(None)
    d = _KERNEL[0] or {}
    c = (d.get('cities') or {}).get(cfg['key'])
    return c if c and c.get('use') and c.get('k') and c.get('pool') else None


def spread_pool(res, binding=None):
    """The residual list spread() measures from: same regime when it has 20,
    else everything, last RESID_M. [(date, resid, binding)] -> [resid]."""
    pool = res
    if binding is not None:
        same = [r for r in res if len(r) > 2 and r[2] == binding]
        if len(same) >= 20:
            pool = same
    return [r[1] for r in pool[-RESID_M:]]


def kernel_distribution(rows, pred, pool, obs_floor, k):
    """P(bracket) from the residual list itself: each residual r (pred - actual)
    is a small normal of width k around pred - r, averaged; truncated below the
    observed floor like distribution(). Keeps the centre peaked and the tails
    the way they were, which one width cannot."""
    cut = (obs_floor - 0.5) if obs_floor is not None else None
    f = lambda x: statistics.mean(_phi((x - pred + r) / k) for r in pool)
    base = 1.0 - f(cut) if cut is not None else 1.0
    if base < 1e-6:
        base, cut = 1.0, None
    ps = []
    for r in rows:
        lo = (r['lo'] - 0.5) if r['lo'] is not None else -1e9
        hi = (r['hi'] + 0.5) if r['hi'] is not None else 1e9
        if cut is not None:
            lo, hi = max(lo, cut), max(hi, cut)
        ps.append(max(0.0, (f(hi) - f(lo)) / base))
    s = sum(ps) or 1.0
    return [p / s for p in ps]


# THE TAIL MARGIN (2026-11-01, user: "add the tail margin too"). The 11-01 audit: four noon locks that gave the settled
# bracket under 5% carry 35% of New York's log loss (09-10, 09-21, 10-17, 10-22). Each bracket the day can still reach
# gets (1 - e) p + e / n; brackets the observed high has already passed stay at zero (a margin there would be the
# 09-04 Denver bug, odds on a day that already happened), and a binding day -- the high is in -- gets none. Highs only:
# the lows' locks are mostly binding at 8 AM, and their worst tail (09-19, 100% on a bracket that lost) is not one a
# margin reaches. e defaults to 0; the live tail court in tune.py sets it from the live locks on log loss.
def tail_mix(rows, ps, obs_floor, binding, e):
    """-> (ps with the margin, indices it spread over); (ps, None) when off"""
    if not e or binding or not ps:
        return ps, None
    cut = (obs_floor - 0.5) if obs_floor is not None else None
    open_ = [i for i, r in enumerate(rows) if cut is None or r['hi'] is None or r['hi'] + 0.5 > cut]
    if len(open_) < 2:
        return ps, None
    e = float(e)
    out = [((1.0 - e) * p + e / len(open_)) if i in open_ else 0.0 for i, p in enumerate(ps)]
    t = sum(out) or 1.0
    return [p / t for p in out], open_


def ladder_probs(cfg, rows, pred, sd, obs_floor, res, binding):
    """The live ladder: the city's kernel over its residual pool when the
    court ruled for it and the day is still open; the normal otherwise (a
    binding floor keeps the exact-figure spread logic, which the kernel study
    did not replay). Then the tail margin, where the tail court has set one."""
    kc = kernel_court(cfg)
    ps = None
    if kc and not binding:
        pool = spread_pool(res, binding)[-int(kc['pool']):]
        if len(pool) >= 20:
            ps = kernel_distribution(rows, pred, pool, obs_floor, float(kc['k']))
    if ps is None:
        ps = distribution(rows, pred, sd, obs_floor)
    e = float(cfg.get('tail_margin') or 0.0) if cfg.get('kind') != 'low' else 0.0
    ps, open_ = tail_mix(rows, ps, obs_floor, binding, e)
    _TL.tail_last = {'e': e, 'open': open_} if open_ else None   # stamped on the lock (make_lock reads it)
    return ps


def distribution(rows, pred, sd, obs_floor):
    """P(reported integer high lands in each bracket).

    Brackets are integer-valued, so a bracket [lo, hi] covers the real
    interval [lo-0.5, hi+0.5).  Mass below the observed-so-far high is
    impossible; truncate there and renormalise.
    """
    sd = max(sd, 0.15)
    cut = (obs_floor - 0.5) if obs_floor is not None else None
    base = 1.0 - _phi((cut - pred) / sd) if cut is not None else 1.0
    if base < 1e-6:                     # obs already past everything the model knew
        base, cut = 1.0, None
    ps = []
    for r in rows:
        lo = (r['lo'] - 0.5) if r['lo'] is not None else -1e9
        hi = (r['hi'] + 0.5) if r['hi'] is not None else 1e9
        if cut is not None:
            lo, hi = max(lo, cut), max(hi, cut)
        ps.append(max(0.0, (_phi((hi - pred) / sd) - _phi((lo - pred) / sd)) / base))
    s = sum(ps) or 1.0
    return [p / s for p in ps]


# --------------------------------------------------------------- scoring ----
def which(rows, t):
    """Index of the bracket a reported temperature falls in."""
    r = math.floor(t + 0.5)
    for i, b in enumerate(rows):
        if (b['lo'] is None or r >= b['lo']) and (b['hi'] is None or r <= b['hi']):
            return i
    return None


def load_log(out):
    try:
        with open(out) as f:
            return json.load(f)
    except Exception:
        return {'history': []}


def fetch_settled(cfg, limit=400):
    """Past events -> their own bracket ladder plus which bracket settled yes.

    The ladder is re-centred by Kalshi every day (Sep 3 ran 83-84/85-86/87-88,
    Sep 4 ran 84-85/86-87/88-89), so a past day must be scored against the
    ladder it actually traded, never today's.
    """
    d = get_json('https://api.elections.kalshi.com/trade-api/v2/markets'
                 '?series_ticker=%s&status=settled&limit=%d' % (cfg['series'], limit))
    # THE LIVE LISTING NOW STOPS AT ABOUT SEVEN WEEKS (seen 2026-12-29: 288 markets, 11-10..12-27, no cursor, for
    # limit 400); older settled markets moved to /historical/markets, newest first, same fields. Top up from there to
    # the same `limit`, so the set is again the most recent `limit` settled markets (the tuner's replay days fell 67 -> 48).
    _have = set(m.get('ticker') for m in d.get('markets', []))
    if len(_have) < limit:
        try:
            _h = get_json('https://api.elections.kalshi.com/trade-api/v2/historical/markets'
                          '?series_ticker=%s&limit=%d' % (cfg['series'], limit))
            d['markets'] = (d.get('markets', []) + [m for m in _h.get('markets', []) if m.get('ticker') not in _have])[:limit]
        except Exception as e:
            print('historical settled markets unavailable (%s); the live listing alone' % e)
    ev = collections.defaultdict(list)
    # THE EXCHANGE PUBLISHES THE FIGURE ITSELF, not merely which rung paid.
    # expiration_value carries the settled temperature to two decimals and is
    # present on every settled market checked -- 469 of 469 across the seven
    # cities, agreeing with the winning bracket on 466. It is stamped onto every
    # row of the event so settle_corrected() can restore the exact number rather
    # than nudging to a bracket edge, and so any future caller has it without a
    # second request.
    val = {}
    for m in d.get('markets', []):
        v = m.get('expiration_value')
        if v not in (None, ''):
            try:
                val[m['event_ticker']] = float(v)
            except ValueError:
                pass
    for m in d.get('markets', []):
        f, c, st = m.get('floor_strike'), m.get('cap_strike'), m.get('strike_type')
        if st == 'between':
            lo, hi = float(f), float(c)
        elif st in ('less', 'less_or_equal'):
            hi = float(c if c is not None else f)
            lo, hi = None, hi - (1.0 if st == 'less' else 0.0)
        else:
            lo = float(f)
            lo, hi = lo + (1.0 if st == 'greater' else 0.0), None
        ev[m['event_ticker']].append({'label': m.get('yes_sub_title') or '',
                                      'lo': lo, 'hi': hi,
                                      'yes': m.get('result') == 'yes',
                                      'value': val.get(m['event_ticker'])})
    for k in ev:
        ev[k].sort(key=lambda r: (r['lo'] if r['lo'] is not None else -999))
    return ev


def settle_corrected(daily, settled):
    """`daily` with every settled day forced to agree with the exchange.

    WHY THIS EXISTS.  Kalshi resolves on "the first official non-preliminary
    report" and explicitly ignores later revisions. IEM does not: its daily
    max_temp_f is revised after the fact. Measured 2026-09-05 across 466 settled
    markets, the two disagree on five -- and IEM is LOW on all five, because it
    has since corrected values downward:

        New York    2026-09-04   IEM now 83.0   exchange settled 84-85
        Chicago     2026-09-04   IEM now 92.0   exchange settled 93-94
        Miami       2026-09-04   IEM now 90.0   exchange settled 91-92
        Miami       2026-08-29   IEM now 85.0   exchange settled 90-91
        Los Angeles 2026-09-03   IEM now 77.0   exchange settled 78-79

    New York is the proof: the record STORED 84.0 that day, the exchange settled
    84-85, and IEM today says 83.0. It agreed at the time and drifted afterwards.

    So a re-fetch scores old days against numbers the exchange never used, and
    every fitted quantity that takes its actuals from `daily` -- the rolling
    bias, the peak offset, the residual spread -- inherits that drift.

    IT USED TO SAY a settled bracket is not a temperature, and nudged the value
    to the nearest edge of the bracket that paid. The exchange publishes the
    temperature: expiration_value, present on 469 of 469 settled markets across
    the seven cities. So the exact figure is restored where it exists, and the
    bracket-edge nudge survives only as the fallback for a day that somehow
    carries a result without a value.

    This matters beyond tidiness. Scored against those exact figures over 59 New
    York days, IEM's Central Park daily max is the settlement to 0.03degF MAE --
    97% exactly right, 100% within a degree. Nudging to a bracket edge threw
    away most of that precision on the days it fired; every fitted quantity that
    takes its actuals from `daily` now gets the number the exchange used.
    """
    if not settled:
        return daily, 0
    out = dict(daily)
    fixed = 0
    for evk, lad in settled.items():
        try:
            k = datetime.datetime.strptime(evk.split('-')[1], '%y%b%d').date().isoformat()
        except Exception:
            continue
        a = out.get(k)
        if a is None:
            continue
        win = next((r for r in lad if r.get('yes')), None)
        if not win:
            continue
        exact = win.get('value')
        if exact is not None:
            if abs(a - exact) < 1e-9:
                continue
            out[k] = exact
            how = 'exchange value'
        else:
            lo, hi = win.get('lo'), win.get('hi')
            if lo is not None and a < lo:
                out[k] = lo
            elif hi is not None and a > hi:
                out[k] = hi
            else:
                continue
            how = 'nearest edge of %s' % (win.get('label') or 'the settled rung')
        fixed += 1
        print('  settled override %s: IEM %.1f -> %.1f (%s)'
              % (k, a, out[k], how))
    return out, fixed


def backfill(fcm, bias_of, daily, obh, settled, sd_lock,
             cfg=None, h0_of=None, res=None):
    """What we WOULD have locked at noon on each past day, scored.

    Uses only information available at noon that day. Flagged backtest=true so
    it is never shown as a live lock. Contemporaneous market prices are not
    recoverable for these days, so they score us only.

    WALK-FORWARD, INCLUDING THE FITTED CONSTANTS.  The per-model bias was always
    fitted only on days before k, which is the honest way round. The other two
    numbers were not: HOURLY_PEAK_OFFSET is a mean over every day in the record
    and the spread came from every residual in it, and both were then used to
    score the very days they were measured on. Day k was helping to set its own
    yardstick.

    The leak is small -- one day is 1/71st of a mean, and the argmax bracket is
    driven by the prediction rather than the spread -- but "small" is a claim,
    and a backtest that grades itself has no standing to make it. Both are now
    refitted per day on days strictly before k, falling back to the defaults
    early on when there is not enough history, which is exactly what would have
    been known at the time.
    """
    by_date = {}
    for evk, lad in settled.items():
        try:
            d = datetime.datetime.strptime(evk.split('-')[1], '%y%b%d').date()
        except Exception:
            continue
        by_date[d.isoformat()] = lad

    def act(k):
        return daily.get(k)

    fc = fcm[MODELS[0]] if MODELS[0] in fcm else list(fcm.values())[0]
    keys = sorted(k for k in by_date if k in fc and len(fc[k]) >= 20)
    out = []
    for k in keys:
        a = act(k)
        if a is None:
            continue
        prior = [p for p in sorted(x for x in fc if x < k)[-BIAS_K:]
                 if len(fc[p]) >= 20 and act(p) is not None]
        if len(prior) < BIAS_MIN:
            continue
        b = bias_of(prior)
        oh = obh.get(k) or {}
        run = max([v for h, v in oh.items() if h <= LOCK_HOUR] or [-99.0])
        # the station offset as it would have been measured that morning
        off_k = HOURLY_PEAK_OFFSET
        if cfg is not None and h0_of is not None:
            m_k = measure_offset(cfg, {d: v for d, v in obh.items() if d < k},
                                 {d: v for d, v in daily.items() if d < k}, h0_of)
            off_k = m_k[0] if m_k else OFFSET_DEFAULT
        obs = run + off_k if run > -90 else None
        yk = (datetime.date(*map(int, k.split('-'))) - datetime.timedelta(days=1)).isoformat()
        fp = point_forecast(fcm, b, k, LOCK_HOUR, daily.get(yk))
        if fp is None:
            continue
        pred = max([x for x in (obs, fp) if x is not None])
        lad = by_date[k]
        # the spread as it would have looked that morning, not as it looks now
        sd_k = sd_lock
        if res is not None:
            past = [r for r in res if r[0] < k]
            if len(past) >= 20:
                sd_k, _ = spread(past, LOCK_HOUR)
        ps = distribution(lad, pred, sd_k, run if run > -90 else None)   # cut at the reading, not reading + offset
        bi = max(range(len(lad)), key=lambda i: ps[i])
        ai = which(lad, a)
        truth = next((r['label'] for r in lad if r['yes']), None) \
            or (lad[ai]['label'] if ai is not None else None)
        out.append({
            'date': k, 'event': 'KXHIGHNY', 'backtest': True,
            'actual': a, 'actual_bracket': truth,
            'hit': lad[bi]['label'] == truth,
            'err': round(pred - a, 2),
            'lock': {'at': k + 'T12:00 ET (backtest)', 'pick': lad[bi]['label'],
                     'p': round(ps[bi], 4), 'pred': round(pred, 2),
                     'sd': round(sd_k, 2),
                     'obs_at_lock': obs, 'market_pick': None, 'market_p': None,
                     'ladder': [{'label': r['label'], 'lo': r['lo'], 'hi': r['hi'],
                                 'ours': round(p, 4), 'market': None}
                                for r, p in zip(lad, ps)]},
        })
    return out


# ---------------------------------------------------------------- money ----
# A bracket hit-rate says nothing about profit: 80c to win 20c and 30c to win
# 70c both score one square.  What decides whether any of this is worth doing
# is what the recommended bet would have RETURNED, so each lock records the bet
# it would have placed -- side, price, fee, stake -- and settlement grades it.
#
# This can only ever start live.  Kalshi's candlestick endpoint 404s and a
# settled market quotes 0 or 100, so no historical entry price is recoverable;
# the backfilled days carry no prices at all and are excluded by construction.
# THE ACTUAL BANKROLL. Every stake, the daily cap and the P&L are quoted
# against this one number, and it is small on purpose: the user is starting with
# $10 and a suggestion of "8% of bankroll" means nothing if the arithmetic
# underneath assumed $500. At this size CONTRACTS are the real unit -- quarter
# Kelly on $10 buys one or two of them -- and Kalshi's fee rounds UP to the cent
# per ORDER, so a single contract pays about 2c where a hundred pay 1.35c each.
# fee_of() already computes the single-contract worst case, so the edge shown
# here is the one a small order actually gets.
BANKROLL = 10.0
KELLY_DIV = 4.0

def fee_of(price):
    """Kalshi's per-contract trading fee, charged on entry: ceil(0.07 p (1-p)
    * 100)/100, capped at 3.5c.  It peaks at a 50c contract, which is exactly
    where thin edges live, so an edge that ignores it is not an edge."""
    return min(0.035, math.ceil(0.07 * price * (1 - price) * 100) / 100.0)


# HOW FAR WE ARE ALLOWED TO DISAGREE, measured rather than chosen.
#
# _kalshi/market_study.py bins 1,065 hour-rows of real quotes by how far our
# probability sat from the market's, and asks who ended up closer to what
# happened. The answer is not monotonic and the last line is brutal:
#
#     gap          n     our brier   mkt brier
#     10-20 pts   961      0.0971      0.0852   market wins by 12%
#     20-30 pts   219      0.1349      0.1952   we win by 31%
#     30-50 pts   205      0.1979      0.2002   level
#     50+  pts    213      0.5595      0.1065   MARKET WINS BY 81%
#
# A Brier of 0.56 is not "slightly off". It is being confidently wrong, over and
# over. Past about half the board, a disagreement with a liquid market has never
# been an edge -- it has been this model breaking, and the panel was sizing real
# money against it. Miami's 88-89 rung this morning sat 52 points from the
# market and wanted 65% of the bankroll.
#
# So: rungs we disagree with by more than this are not traded. They are not
# hidden either -- they still render on the ladder, where a 50-point gap is
# worth looking at as a bug report.
MAX_DISAGREE = 0.50


# THE CHEAPEST CONTRACTS HAVE NEVER ONCE PAID.
#
# Every chosen bet in the record, 1,065 of them, split by what it cost:
#
#     price      bets   winrate   ret/$1   cumulative
#      0- 5c      435       0%     -0.94     -410.00
#      5-10c       51       6%     -0.28      -14.49
#     10-25c      106      27%     +0.67      +71.12
#     25-50c      178      55%     +0.44      +79.10
#     50-75c      141      87%     +0.40      +55.82
#     75c+        154      91%     +0.00       +0.33
#
# Four hundred and thirty-five bets at a nickel or less, and NOT ONE of them
# won. That is the whole loss: the strategy is -218 units overall and +206 with
# nothing under a dime in it.
#
# WHY, and it is not the obvious reason. The calibration is fine in the
# aggregate -- across all rung-hours we say 14% and it happens 15%. But bets are
# not a random sample of rung-hours, they are the subset where we disagree with
# the market MOST, and that is exactly where our number is most inflated. Buying
# only where we are the most out of line with a liquid market is the winner's
# curse with the safety off. It is the same finding as MAX_DISAGREE from the
# other end: there by how far we disagree, here by what the disagreement costs.
#
# The floor is a dime, not a quarter, deliberately: 10-25c is the single best
# band in the record at +0.67 per $1, and a quarter would throw it away.
MIN_PRICE = 0.10
# NO BET UNDER FOUR CENTS OF EDGE. The plan used to list anything above half
# a cent after the fee, so a 2c headline and a 1c "also" sat in the plan box
# looking like instructions. A cent is the tick; two cents is inside the
# noise of a quote; four is the floor below which nothing is worth typing.
MIN_EDGE = 0.04
# THE EDGE FLOOR IS PRICE-AWARE (2026-09-07). Measured on 3,237 replayed
# hour-rows at real quotes: under 20c of edge the 7 AM-1 PM bets return about
# nothing in every city and LOSE outright under a 30c price (New York -0.22
# to -0.42 per $1, Las Vegas -0.62 to -1.00, Austin -0.78 to -0.87); at 20c
# and over they return +0.7 to +1.7. The floor is 20c, or 10c once the price
# is 30c or more. On the record it keeps the total profit and lifts return
# per dollar from +0.44 / +0.35 / +0.17 to +0.68 / +0.60 / +0.61 on a third
# fewer bets. MIN_EDGE stays as the tick floor the panel's prose refers to.
EDGE_FLOOR = 0.20
EDGE_FLOOR_PRICED = 0.10
EDGE_PRICE = 0.30


def edge_ok(ev, price):
    """Whether an edge at this price clears the measured floor."""
    return ev >= EDGE_FLOOR or (price is not None and price >= EDGE_PRICE and ev >= EDGE_FLOOR_PRICED)


def measured_floor():
    """THE FLOOR LEARNS (2026-09-07). price_study.py measures the edge floor
    nightly (edge_floor in price_study.json); when it rests on enough rows the
    typed constants above give way to it. Guardrails: at least 800 scored
    hour-rows behind the table, both classes inside their clamps, and a move
    of at most 5c a night from the values in force, so one odd week cannot
    swing the floor. Returns what was applied, for the log and the lock."""
    global EDGE_FLOOR, EDGE_FLOOR_PRICED, EDGE_PRICE
    try:
        d = json.load(open(os.path.join(HERE, 'price_study.json'))).get('edge_floor') or {}
    except Exception:
        return None
    if (d.get('n') or 0) < 800 or d.get('min') is None or d.get('priced') is None:
        return None
    step = 0.05
    new_min = min(EDGE_FLOOR + step, max(EDGE_FLOOR - step, float(d['min'])))
    new_pr = min(EDGE_FLOOR_PRICED + step, max(EDGE_FLOOR_PRICED - step, float(d['priced'])))
    if not (0.15 <= new_min <= 0.40 and 0.08 <= new_pr <= 0.30):
        return None
    changed = (abs(new_min - EDGE_FLOOR) > 1e-9) or (abs(new_pr - EDGE_FLOOR_PRICED) > 1e-9)
    EDGE_FLOOR, EDGE_FLOOR_PRICED = round(new_min, 2), round(new_pr, 2)
    if d.get('price'):
        EDGE_PRICE = float(d['price'])
    return {'min': EDGE_FLOOR, 'priced': EDGE_FLOOR_PRICED, 'price': EDGE_PRICE, 'n': d.get('n'),
            'measured': bool(d.get('cheap_measured')) and bool(d.get('priced_measured')), 'changed': changed}


def _mkt_p(r):
    """The market's probability for a rung. The working rows carry it as `mid` (fetch_ladder); only the written
    ladder renames it `market`. Found 2026-10-07: every reader here asked for `market`, got None, and so the
    disagreement cap (_wild, since 09-05) never fired in the bake -- only the panel, which reads the written ladder,
    applied it -- and picks_agree saw no market and said yes."""
    v = r.get('market')
    return v if v is not None else r.get('mid')


def _wild(q, market_p):
    """True when our number is too far from the market's to be believed."""
    return market_p is not None and abs(q - market_p) > MAX_DISAGREE


def measured_cap():
    """THE CAP LEARNS (2026-09-07), the same way the edge floor does:
    price_study.py measures it nightly (disagree_cap); the bake applies it on
    800+ morning rows, clamped to 30-70 points, moving at most 5 points a
    night from the value in force. Typed value kept otherwise."""
    global MAX_DISAGREE
    try:
        d = json.load(open(os.path.join(HERE, 'price_study.json'))).get('disagree_cap') or {}
    except Exception:
        return None
    if (d.get('n') or 0) < 800 or d.get('cap') is None:
        return None
    new = min(MAX_DISAGREE + 0.05, max(MAX_DISAGREE - 0.05, float(d['cap'])))
    if not (0.30 <= new <= 0.70):
        return None
    changed = abs(new - MAX_DISAGREE) > 1e-9
    MAX_DISAGREE = round(new, 2)
    return {'cap': MAX_DISAGREE, 'n': d.get('n'), 'changed': changed}




# ------------------------------------------------------ the edge court ----
# A BET IS NAMED ONLY WHERE THE RECORD HAS EARNED ONE (2026-09-27, user: "do them all").
#
# Measured that day on everything live: 54 bets named at the locks since launch won 39% where the
# sheet had said 72%, and returned -19% on the stake (highs 36 bets, -28%). The market's ladder
# beat ours at the noon lock in all three cities (log-loss .786 against 1.036 over 68 city-days; the
# best blend put a weight of ZERO on ours) and at every hour from 6 AM to 6 PM on the trail. And the
# bets are chosen where we disagree with the price most, which is where we were most often the wrong
# one: the pick hit on 6 of 14 bet days against 7 of 9 quiet days in New York, 3 of 9 against 10 of
# 13 in Las Vegas. No slice of the 54 paid on a sample worth the name.
#
# So each market and each leg (the noon lock, the evening plan) has a court over its own last
# EDGE_WINDOW graded bets, one contract each at the price and fee recorded: the gate opens when
# there are at least EDGE_MIN_N of them and their return on the stake is at least its own standard
# error above nothing. Closed, the bake still works out the bet it WOULD have named, writes it down
# as `shadow` beside the lock and grades it at settlement like any other -- the court reads both, so
# a market earns its bets back on the record and not by anyone's say-so. Nothing here is typed to
# fit: the two constants are a sample size and a window.
#
# RE-JUDGED 2026-10-19 ("do 1 2 3 and 4"), and LEFT AS IT IS. New York's noon court was shut 09-28..10-06 while the
# bets it withheld won 6 of 7, which looked like a broken rule. It was not: replayed day by day on what each bake knew
# (it matches the live trail's gate exactly), the court never mixed legs or cities and its window was current; it was
# shut because the record only began 09-05 and half the days carry no bet, so n reached 20 on 10-05, and then sat at
# 0.86 and 0.98 of its own margin for two days before opening 10-07. Six of the "13 withheld bets that went 10-3"
# were never the court's: they were picks_agree (why='disagree', 4 won 2 lost). Causal alternatives on the same days
# (lock leg, every graded bet): this rule 8 named +75c +- 34; ret > 0 at n >= 20, 10 named +62c +- 24; n >= 10 and
# ret >= se, 9 named +54c +- 36; always open, 30 named +37c +- 19. A placebo -- random sets of bets of the same size
# from the same days -- beats every rule's timing 13-42% of the time, so no gate is distinguishable from another at
# 30 bets, and none is adopted. The evening leg, on ITS OWN record (named and withheld), has never reached its
# margin: 37 graded, 18 won, -2c +- 16 per $1; the best its last 30 managed was +10c against a 17c margin (10-18).
# It stays paused by this same rule and reopens only on that record, never on the noon leg's.
EDGE_WINDOW, EDGE_MIN_N = 30, 20
EDGE_GATE = {}          # (market key, leg) -> the court's ruling, set at the start of each run


# AGAINST OUR OWN PICK, ITS OWN COURT (2026-11-01, user: "do them all"). A bet can agree with the market's pick and
# still run against OUR pick: 11-01 at 1:55 PM the sheet named NO on 59 or below while its own pick was 59 or below,
# because the market had it at 78% and we at 55%. On the record such bets are 8 graded, 3 won, +0.09 per $1; the
# bets that back the pick are 32 graded, 24 won, +0.22. So the lock leg is two courts: `lock` for bets with the pick
# and `lock-against` for bets against it, each opening on its own record under the same rule. A bet withheld by the
# against-court is written as a shadow marked why='against', so the report keeps grading it.
def against_pick(b, pick):
    """whether bet `b` runs against the pick `pick` (NO on it, or YES on another range)"""
    if not isinstance(b, dict) or not pick or not b.get('label'):
        return False
    return (b.get('dir') == 'against') == (b['label'] == pick)


# THE NOON BET ON A DISAGREEING DAY, ITS OWN COURT (2026-12-14, user: "focus on whats working with the noon high"). picks_agree
# (10-07) blocked every high bet on a day our top range was not the market's, on 7 such noon bets that had won 2. Its own shadow
# record since then turned the other way: 12 noon bets with our pick on disagreeing days, 9 won, +0.69 per $1 +- 0.28 (October
# 11 of 12; one since, lost). So for the NOON leg a disagreeing day is no longer a flat no: its bets answer to `lock-disagree`,
# a court of their own under the same rule as every other (20 graded, return at least its margin) -- 19 graded, 11 won, +0.43
# +- 0.28 on 12-14, so it opens only when the next one is graded and the record still holds, and shuts again when it slips.
# The evening leg keeps the flat rule: on its disagreeing days it is 30 graded, 13 won, -0.02. Bets against our pick, any day,
# keep their own court. A disagreeing day is one whose block's pick is not its market_pick, or a shadow marked why='disagree'.
def disagree_day(blk, b):
    return (isinstance(b, dict) and b.get('why') == 'disagree') or bool(blk.get('market_pick') and blk.get('pick') and blk['market_pick'] != blk['pick'])


def edge_court(history, leg='lock', against=None, disagree=None):
    rows = []
    for h in sorted((x for x in (history or []) if not x.get('backtest') and x.get('actual_bracket') is not None),
                    key=lambda x: x['date']):
        blk = h.get(leg) or {}
        b = blk.get('bet') or blk.get('shadow')
        if not isinstance(b, dict) or b.get('price') is None or not b.get('label'):
            continue
        if disagree is None:
            if b.get('why') == 'disagree':      # withheld by picks_agree, not by this court: not its evidence
                continue
        elif disagree_day(blk, b) != disagree:
            continue
        if against is not None and against_pick(b, blk.get('pick')) != against:
            continue
        won = (b['label'] == h['actual_bracket']) if b.get('dir') == 'for' else (b['label'] != h['actual_bracket'])
        price = float(b['price'])
        fee = float(b['fee']) if b.get('fee') is not None else fee_of(price)
        rows.append((h['date'], price, ((1.0 - price) if won else -price) - fee, bool(won)))
    rows = rows[-EDGE_WINDOW:]
    n = len(rows)
    out = {'open': False, 'leg': leg + ('-against' if against else '') + ('-disagree' if disagree else ''), 'n': n, 'won': sum(1 for r in rows if r[3]),
           'ret': None, 'se': None, 'need_n': EDGE_MIN_N, 'window': EDGE_WINDOW}
    if n:
        stake = sum(r[1] for r in rows)
        ret = sum(r[2] for r in rows) / stake
        var = sum((r[2] - ret * r[1]) ** 2 for r in rows) / max(1, n - 1)
        se = math.sqrt(var / n) / (stake / n)
        out.update({'ret': round(ret, 3), 'se': round(se, 3), 'since': rows[0][0]})
        out['open'] = bool(n >= EDGE_MIN_N and ret >= se)
    return out


def gate_open(leg='lock'):
    cfg = getattr(_TL, 'cfg', None) or {}
    g = EDGE_GATE.get((cfg.get('key'), leg))
    return True if g is None else bool(g.get('open'))


# THE PICKS MUST AGREE (2026-10-07, user: "go for it" on the New York review). New York's high, settled
# 09-04..10-06: the noon bets on days our top range was ALSO the market's won 11 of 15 and returned +0.19 a contract;
# on days the two picks differed they won 2 of 7 (-0.06), and the evening plan the same way (-0.02 against -0.13).
# When the picks differ the market was right 5 times to our 1 -- the adverse selection the 09-27 review found in all
# three cities. So a HIGH bet is named only when our most likely range is the market's most likely range. The lows
# are untouched (their own court is shut). The bet that WOULD have been named is still written as a shadow marked
# why='disagree', so the report keeps grading the rule; the edge court skips those, since they are not its evidence.
def picks_agree(rows, ps):
    cfg = getattr(_TL, 'cfg', None) or {}
    if cfg.get('kind') == 'low':
        return True
    ours = [(p, r['label']) for r, p in zip(rows, ps) if p is not None]
    mkt = [(_mkt_p(r), r['label']) for r in rows if _mkt_p(r) is not None]
    if not ours or len(mkt) < 2:
        return True                              # no market to disagree with: the court alone decides
    return max(ours)[1] == max(mkt)[1]


def our_pick(rows, ps):
    ours = [(p, r['label']) for r, p in zip(rows, ps) if p is not None]
    return max(ours)[1] if ours else None


def gate_leg(b, rows, ps, leg='lock'):
    """the court a bet answers to: `leg`, or `leg-against` when it runs against our own pick"""
    return leg + '-against' if against_pick(b, our_pick(rows, ps)) else leg


def bet_allowed(rows, ps, leg='lock', b=None):
    if not picks_agree(rows, ps):
        if leg != 'lock':                        # the evening leg keeps the flat rule
            return False
        if b is None:
            b = shadow_bet(rows, ps)             # the noon bet with our pick answers to its own court (see disagree_day)
        return bool(b) and not gate_leg(b, rows, ps, leg).endswith('-against') and gate_open('lock-disagree')
    if b is None:
        b = shadow_bet(rows, ps)
    return gate_open(gate_leg(b, rows, ps, leg)) if b else gate_open(leg)


def withheld(rows, ps, leg='lock'):
    """The bet the sheet would have named and did not -- by a court or by picks_agree -- for the record."""
    b = shadow_bet(rows, ps)
    if not b or bet_allowed(rows, ps, leg, b):
        return None
    if not picks_agree(rows, ps):
        return dict(b, why='disagree') if gate_open(gate_leg(b, rows, ps, leg)) else b
    return dict(b, why='against') if gate_leg(b, rows, ps, leg).endswith('-against') else b


# THE FAVORITE WE AGREE WITH, ON PAPER (2026-12-14, user: "yes set it up", after the noon-high review). On the bake trail
# 09-07..12-13, one bet a day at the first chance 8 AM-1 PM -- the market's favorite at 50-75c, only when it is also OUR
# pick -- won 77% on 73 days, +0.23 per $1 +- 0.08, every month positive; at each single hour +0.19..+0.21, at nearby prices
# +0.19..+0.33; the same bet when we disagree lost 0.12, and the favorite with no model made +0.10. It rides Kalshi's
# favorite-longshot lean (cheap ranges overpriced, favorites under) where our model agrees. Eight rules were tried on that
# sample, so it is recorded FORWARD here, on paper, before any money: written once a day into the entry as `fav`, graded at
# settlement by report.py as its own leg, its court printed each run (edge_court on 'fav'). It never names a bet.
FAV_H0, FAV_H1, FAV_LO, FAV_HI = 8, 13, 0.50, 0.75


def fav_bet(rows, ps):
    """the market's favorite, if it is also our pick and its live ask is 50-75c: a paper YES at that ask"""
    mk = [(_mkt_p(r), i) for i, r in enumerate(rows) if _mkt_p(r) is not None]
    op = our_pick(rows, ps)
    if len(mk) < 2 or not op:
        return None
    i = max(mk)[1]; r = rows[i]; a = r.get('ask')
    if r['label'] != op or a is None or not (FAV_LO <= float(a) < FAV_HI) or not (r.get('ysize') or 0):
        return None
    a = float(a)
    return {'dir': 'for', 'label': r['label'], 'price': a, 'q': round(float(ps[i]), 4) if ps[i] is not None else None,
            'fee': fee_of(a), 'mkt': r.get('mid')}


def best_bet(rows, ps, leg='lock'):
    """The bet to name, or None: see the edge court and picks_agree."""
    return shadow_bet(rows, ps) if bet_allowed(rows, ps, leg) else None


def lock_book(rows, ps, leg='lock'):
    return shadow_book(rows, ps) if bet_allowed(rows, ps, leg) else []


def shadow_bet(rows, ps):
    """The largest gap between our probability and what a side actually costs,
    after the fee.  Both directions: on a six-way ladder buying NO is usually
    where the value sits, because there are five ways to be right."""
    best = None
    for r, p in zip(rows, ps):
        for side, price, q in (('for', r.get('ask'), p),
                               ('against', r.get('nask'), 1.0 - p)):
            if price is None or not (MIN_PRICE <= price < 1):
                continue
            # our q for this side vs the market's own number for the same side
            mp = _mkt_p(r)
            if mp is not None and side == 'against':
                mp = 1.0 - mp
            if _wild(q, mp):
                continue
            ev = q - price - fee_of(price)
            if not edge_ok(ev, price):
                continue
            if best is None or ev > best['ev']:
                cost = price + fee_of(price)
                best = {'dir': side, 'label': r['label'], 'price': round(price, 4),
                        'q': round(q, 4), 'ev': round(ev, 4),
                        'fee': round(fee_of(price), 4),
                        'kelly': round(max(0.0, (q_sized(q, getattr(_TL, 'cfg', None)) - cost)
                                           / (1 - cost)) / KELLY_DIV, 4)
                                 if cost < 1 else 0.0,
                        'size': r.get('nsize') if side == 'against' else r.get('ysize')}
    return best


# THE BLEND BETS, SHADOW ONLY (2026-11-01, user: "yes start on the blend"). The 11-01 audit: the market's ladder beats
# ours on log loss at every hour, yet a blend carrying 30-45% of ours beat the market alone from 7 AM to 1 PM on the
# 25 trail days (noon .74 against .77) -- ours adds information, the market adds calibration. The 10-19 study fit 15%
# by leave-one-day-out and found no noon bet cleared the edge floor at that weight. So both weights are written on
# every high's lock: the bet shadow_bet would name off the blended ladder, at the same asks, fee, edge floor and cap.
# Never named, never staked, never read by the edge court; report.py grades them forward as their own legs. A ruling
# needs EDGE_MIN_N graded bets on a weight, judged the way the edge court judges a leg.
BLEND_SHADOW_WS = (0.15, 0.35)


def blend_bets(rows, ps):
    """{weight on ours: the bet off that blend, or None for no bet}; None when the market is not fully priced"""
    cfg = getattr(_TL, 'cfg', None) or {}
    if cfg.get('kind') == 'low' or not rows or ps is None:
        return None
    mids = [_mkt_p(r) for r in rows]
    if any(m is None for m in mids) or any(p is None for p in ps):
        return None
    mt, ot = (sum(mids) or 1.0), (sum(ps) or 1.0)
    out = {}
    for w in BLEND_SHADOW_WS:
        bl = [w * p / ot + (1.0 - w) * m / mt for p, m in zip(ps, mids)]
        b = shadow_bet(rows, bl)
        out['%.2f' % w] = dict(b, top=rows[max(range(len(bl)), key=lambda i: bl[i])]['label']) if b else \
            {'none': True, 'top': rows[max(range(len(bl)), key=lambda i: bl[i])]['label']}
    return out


def shadow_book(rows, ps):
    """Every bet the plan names at lock -- the headline and the ALSOs -- so the
    record can grade the whole plan, not just its first line. 2026-09-05's plan
    was NO 79-80 and YES 78-or-below; both lost; only the first was scored."""
    out = []
    for r, p in zip(rows, ps):
        for side, price, q in (('for', r.get('ask'), p), ('against', r.get('nask'), 1.0 - p)):
            if price is None or not (MIN_PRICE <= price < 1):
                continue
            mp = _mkt_p(r)
            if mp is not None and side == 'against':
                mp = 1.0 - mp
            if _wild(q, mp):
                continue
            ev = q - price - fee_of(price)
            cost = price + fee_of(price)
            if not edge_ok(ev, price) or cost >= 1:
                continue
            out.append({'dir': side, 'label': r['label'], 'price': round(price, 4),
                        'q': round(q, 4), 'ev': round(ev, 4), 'fee': round(fee_of(price), 4),
                        'kelly': round(max(0.0, (q_sized(q, getattr(_TL, 'cfg', None)) - cost)
                                           / (1 - cost)) / KELLY_DIV, 4)})
    out.sort(key=lambda b: -b['ev'])
    return out


def book_value(rows, ps, bankroll=None):
    """Expected dollars from today's whole book, capped by what is on offer.

    Edge per contract is exactly `ev` -- pay cost, receive $1 with probability
    q, so the expectation is q - cost. Multiply by the number of contracts that
    can actually be bought and it is dollars, not basis points.

    This is the number the strategy is really trying to maximise. Accuracy
    without size is a hobby: the largest edge on the board tonight was 41c with
    $2 behind it, while the deepest market had $349 and a 3c edge.
    """
    bankroll = bankroll or BANKROLL
    ev = stake = 0.0
    n = 0
    for r, p in zip(rows, ps):
        for side, price, q, size in (('for', r.get('ask'), p, r.get('ysize')),
                                     ('against', r.get('nask'), 1.0 - p, r.get('nsize'))):
            if price is None or not (MIN_PRICE <= price < 1):
                continue
            mp = _mkt_p(r)
            if mp is not None and side == 'against':
                mp = 1.0 - mp
            if _wild(q, mp):
                continue
            e = q - price - fee_of(price)
            if not edge_ok(e, price):
                continue
            cost = price + fee_of(price)
            if cost >= 1:
                continue
            f = max(0.0, (q_sized(q, getattr(_TL, 'cfg', None)) - cost) / (1 - cost)) / KELLY_DIV
            want = (bankroll * f) / cost
            fill = want if size is None else min(want, float(size))
            if fill <= 0:
                continue
            ev += fill * e
            stake += fill * cost
            n += 1
    return {'ev': round(ev, 2), 'stake': round(stake, 2), 'n': n}


# ----------------------------------------------------------- real trades ----
# The P&L above is hypothetical: quarter Kelly, filled at the ask. What was
# actually done is a different number and the more useful one, so it is kept in
# a plain file the user appends to (_kalshi/trades.csv) and scored here against
# the same settlements. Deliberately tolerant about how a strike is written --
# a ledger that rejects "78-" because it wanted "78 or below" will not get kept.
TRADES = os.path.join(HERE, 'trades.csv')


def parse_strike(txt):
    """'84-85' / '78 or below' / '90+' / '<=78' -> (lo, hi), either may be None."""
    t = str(txt).lower().replace('\u00b0', '').replace('\u2264', '<=').replace('\u2265', '>=')
    nums = [int(x) for x in re.findall(r'\d+', t)]
    if len(nums) >= 2:
        return min(nums[0], nums[1]), max(nums[0], nums[1])
    if not nums:
        return None
    n = nums[0]
    if any(w in t for w in ('below', 'under', 'less', '<')) or t.rstrip().endswith('-'):
        return None, n
    if any(w in t for w in ('above', 'over', 'greater', '>')) or t.rstrip().endswith('+'):
        return n, None
    return n, n            # a bare number: treat as its own bracket


def load_trades(market_key):
    """Rows for one market, as dicts. A bad line is reported, never fatal."""
    out = []
    if not os.path.exists(TRADES):
        return out
    short = market_key.split('_')[0]
    try:
        with open(TRADES) as f:
            body = [l for l in f if l.strip() and not l.lstrip().startswith('#')]
        for i, row in enumerate(csv.DictReader(body)):
            if not row.get('date') or not row.get('market'):
                continue
            if row['market'].strip().lower() not in (short, market_key):
                continue
            try:
                price = float(row['price'])
                if price > 1.5:              # written in cents
                    price /= 100.0
                side = row['side'].strip().lower()
                bounds = parse_strike(row['strike'])
                if bounds is None or side not in ('yes', 'no'):
                    raise ValueError('side or strike not understood')
                out.append({'date': row['date'].strip(), 'side': side,
                            'lo': bounds[0], 'hi': bounds[1], 'price': price,
                            'contracts': float(row['contracts']),
                            'fee': (float(row['fee']) / 100.0) if row.get('fee') else None,
                            'note': (row.get('note') or '').strip()})
            except Exception as e:
                print('trades.csv line %d ignored (%s): %s' % (i + 2, e, row))
    except Exception as e:
        print('could not read trades.csv: %s' % e)
    return out


def score_trades(trades, hist):
    """Real P&L: cost is price plus fee, a winner pays $1, a loser pays nothing."""
    done, open_ = [], []
    for t in trades:
        h = hist.get(t['date'])
        if not h or h.get('actual_bracket') is None:
            open_.append(t)
            continue
        # match by BOUNDS, not by label: the ladder re-centres daily and the
        # user writes "78-", not "78\u00b0 or below"
        lad = (h.get('lock') or {}).get('ladder') or []
        mine = None
        for r in lad:
            if r.get('lo') == t['lo'] and r.get('hi') == t['hi']:
                mine = r['label']
                break
        if mine is None:
            print('trade %s: no range with those bounds that day, skipped' % t['date'])
            continue
        won = (mine == h['actual_bracket']) if t['side'] == 'yes' \
              else (mine != h['actual_bracket'])
        fee = t['fee'] if t['fee'] is not None else fee_of(t['price'])
        cost = t['price'] + fee
        pl = t['contracts'] * ((1 - cost) if won else -cost)
        done.append(dict(t, bracket=mine, settled=h['actual_bracket'], won=won,
                         cost=round(cost, 4), pl=round(pl, 2),
                         provisional=bool(h.get('provisional'))))
    return done, open_


# ------------------------------------------------------- portfolio import ----
# Real fills, straight from the exchange, so the ledger needs no typing. Kalshi
# authenticates with an RSA key: every request carries the key id, a millisecond
# timestamp, and an RSA-PSS/SHA256 signature over `timestamp + METHOD + path`.
#
# THE KEY NEVER TOUCHES THIS REPO. Both values are read from the environment and
# come from GitHub Actions secrets, which the account owner sets themselves:
#   KALSHI_API_KEY_ID    the key's uuid
#   KALSHI_PRIVATE_KEY   the PEM, newlines and all
# With either missing this whole path no-ops and trades.csv remains the ledger.
# BANKROLL IS NOT PUBLISHED. kalshi_*.json is served by GitHub Pages, so every
# field in it is world-readable -- `curl` on the URL returns it with no browser
# and no session. The account's live cash balance sat in `today.bankroll` for
# anyone who looked. It is now served privately by the cron worker's /positions
# endpoint instead, behind a token.
#
# The number is still READ here, because sizing has to divide by something. It
# just does not go in the file.
#
# HONEST RESIDUAL: the contract counts that remain are derived from it, and the
# quantities they are derived from (our q, the price) are published, so a
# determined reader can still work the pot out to within a rounding. Closing
# that means moving sizing into the page against the private feed, which is the
# next step rather than this one.
KALSHI_BASE = 'https://api.elections.kalshi.com'


def _signer():
    kid = os.environ.get('KALSHI_API_KEY_ID')
    pem = os.environ.get('KALSHI_PRIVATE_KEY')
    if not kid or not pem:
        return None
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except ImportError:
        print('portfolio: cryptography not installed, skipping API import')
        return None
    try:
        key = serialization.load_pem_private_key(
            pem.replace('\\n', '\n').encode(), password=None)
    except Exception as e:
        print('portfolio: private key could not be loaded (%s)' % type(e).__name__)
        return None

    def sign(method, path):
        ts = str(int(time.time() * 1000))
        sig = key.sign((ts + method + path).encode(),
                       padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                   salt_length=padding.PSS.DIGEST_LENGTH),
                       hashes.SHA256())
        return {'KALSHI-ACCESS-KEY': kid,
                'KALSHI-ACCESS-TIMESTAMP': ts,
                'KALSHI-ACCESS-SIGNATURE': base64.b64encode(sig).decode()}
    return sign


def portfolio_get(sign, path, params=''):
    """Signed GET. The signature covers the PATH ONLY -- query string excluded."""
    req = urllib.request.Request(KALSHI_BASE + path + params,
                                 headers=dict(sign('GET', path),
                                              **{'Accept': 'application/json',
                                                 'User-Agent': 'bluishvoid/1.0'}))
    return json.loads(urllib.request.urlopen(req, timeout=45).read())


def decode_ticker(tk, lookup):
    """KXHIGHNY-26SEP05-B85.5 -> (date, lo, hi). `B` carries its own bounds; `T`
    is a threshold whose direction the ticker does not record, so those are
    looked up once and cached."""
    parts = tk.split('-')
    if len(parts) < 3:
        return None
    try:
        d = datetime.datetime.strptime(parts[1], '%y%b%d').date().isoformat()
    except Exception:
        return None
    suf = parts[2]
    if suf.startswith('B'):
        try:
            mid = float(suf[1:])
            return d, int(math.floor(mid)), int(math.ceil(mid))
        except Exception:
            return None
    if tk not in lookup:
        try:
            m = json.loads(get('%s/trade-api/v2/markets/%s'
                               % (KALSHI_BASE, urllib.parse.quote(tk))))['market']
            lookup[tk] = (m.get('floor_strike'), m.get('cap_strike'), m.get('strike_type'))
        except Exception:
            lookup[tk] = None
    got = lookup[tk]
    if not got:
        return None
    lo, hi, st = got
    if st == 'less':
        return d, None, int(hi) - 1 if hi is not None else None
    if st == 'greater':
        return d, int(lo) + 1 if lo is not None else None, None
    return d, int(lo) if lo is not None else None, int(hi) if hi is not None else None


_FILLS_CACHE = []          # one page-through per process, shared by all markets
_FILLS_LOCK = threading.Lock()


def fetch_balance():
    """The real bankroll, from the exchange. Returns dollars, or None.

    Hardcoding it means editing source every time the pot changes, and the pot
    is meant to change -- that is the whole point. With the read-scoped key set
    this tracks the actual balance, so every stake on the panel is sized against
    what is really there. Without the key it falls back to BANKROLL.
    """
    sign = _signer()
    if not sign:
        return None
    try:
        j = portfolio_get(sign, '/trade-api/v2/portfolio/balance')
        # `balance` is in cents; newer responses also carry a _dollars form
        if j.get('balance_dollars') is not None:
            return float(j['balance_dollars'])
        if j.get('balance') is not None:
            return float(j['balance']) / 100.0
    except Exception as e:
        print('portfolio: balance unavailable (%s)' % e)
    return None


_POS_CACHE = []


def fee_ratio(cfg, fills):
    """WHAT THE ACCOUNT PAID IN FEES AGAINST THE TAKER FORMULA (2026-09-13).

    Every edge the plan quotes assumes fee_of(): the taker's ceil(0.07 p (1-p)).
    A resting order is said to pay about a quarter of that, and Kalshi's fee
    PDF would not load to confirm it. The portfolio positions carry
    fees_paid_dollars per market; against the taker fee implied by this
    account's fills on the same market that is a measurement, not a claim.
    Returns {n, ratio} -- the ratio only, never the dollars (see redact_money).
    """
    if not fills:
        return None
    if not _POS_CACHE:
        sign = _signer()
        got = None
        if sign:
            try:
                got = []
                cursor = None
                for _ in range(10):
                    params = '?limit=200&settlement_status=all' + ('&cursor=' + cursor if cursor else '')
                    j = portfolio_get(sign, '/trade-api/v2/portfolio/positions', params)
                    got += j.get('market_positions') or []
                    cursor = j.get('cursor')
                    if not cursor:
                        break
            except Exception as e:
                print('portfolio positions: %s: %s' % (type(e).__name__, e))
                got = None
        _POS_CACHE.append(got)
    pos = _POS_CACHE[0]
    if not pos:
        return None
    paid = {p.get('ticker'): p.get('fees_paid_dollars') for p in pos if p.get('ticker')}
    num = den = 0.0
    n = 0
    by_ticker = collections.defaultdict(float)
    for t in fills:
        if t.get('ticker') and t.get('price') is not None and t.get('contracts'):
            by_ticker[t['ticker']] += fee_of(float(t['price'])) * float(t['contracts'])
    for tk, taker in by_ticker.items():
        fp = paid.get(tk)
        if fp is None or taker <= 0:
            continue
        try:
            fp = float(fp)
        except Exception:
            continue
        num += fp
        den += taker
        n += 1
    if not n or den <= 0:
        return None
    return {'n': n, 'ratio': round(num / den, 2)}


def _all_fills():
    """Every fill on the account, fetched ONCE. Called per market otherwise,
    which would page through the whole history seven times a run for no reason
    and for no thanks from the rate limiter."""
    with _FILLS_LOCK:
        return _all_fills_locked()


def _all_fills_locked():
    if _FILLS_CACHE:
        return _FILLS_CACHE[0]
    sign = _signer()
    if not sign:
        _FILLS_CACHE.append(None)
        return None
    got, cursor = [], None
    try:
        for _ in range(20):                       # 200 a page; plenty of history
            params = '?limit=200' + ('&cursor=' + cursor if cursor else '')
            j = portfolio_get(sign, '/trade-api/v2/portfolio/fills', params)
            got += j.get('fills') or []
            cursor = j.get('cursor')
            if not cursor:
                break
        print('portfolio: %d fills on the account' % len(got))
    except urllib.error.HTTPError as e:
        print('portfolio: HTTP %s -- check the key id, that the PEM matches it, '
              'and that the key has the read scope' % e.code)
        got = None
    except Exception as e:
        print('portfolio: %s: %s' % (type(e).__name__, e))
        got = None
    _FILLS_CACHE.append(got)
    return got


def fetch_fills(cfg, lookup):
    """This market's fills, as trade rows in the same shape as trades.csv."""
    fills = _all_fills()
    if fills is None:
        return None
    out = []
    try:
        if True:
            for f in fills:
                tk = f.get('ticker') or ''
                if not tk.startswith(cfg['series'] + '-'):
                    continue
                dec = decode_ticker(tk, lookup)
                if not dec:
                    continue
                d, lo, hi = dec
                # `side` is which contract was bought; `action` says buy or sell.
                # A sale is an exit, not a new position -- skip rather than
                # score it as a fresh bet in the opposite direction.
                if (f.get('action') or 'buy') != 'buy':
                    continue
                side = (f.get('side') or 'yes').lower()
                cents = f.get('yes_price') if side == 'yes' else f.get('no_price')
                if cents is None:
                    continue
                out.append({'date': d, 'side': side, 'lo': lo, 'hi': hi,
                            'price': float(cents) / 100.0,
                            'contracts': float(f.get('count') or 0),
                            'fee': None, 'note': 'api', 'ticker': tk,
                            'at': f.get('created_time'),
                            'id': f.get('trade_id') or f.get('order_id')})
    except Exception as e:
        print('portfolio: %s: %s' % (type(e).__name__, e))
        return None
    if out:
        print('%s portfolio: %d fills' % (cfg['key'], len(out)))
    return out


# ---------------------------------------------------------------- PRIVACY ----
def redact_money(doc):
    """Strip every dollar figure from the document before it is published.

    WHY THIS EXISTS.  kalshi_*.json is served by GitHub Pages, so every field in
    it is world-readable -- `curl` never sees the panel's token gate. The bet
    grades were being published in dollars, and that was worse than it looked:
    `grade_bet` stakes BANKROLL * kelly, and main() sets BANKROLL from
    `fetch_balance()` -- the REAL account balance. Both `staked` and `kelly`
    were published, so `staked / kelly` handed anyone the balance, day by day.
    Two cities agreed to the cent on the same date ($146.04 / $146.13 on
    2026-09-07), which is what proved it was one real account and not a
    notional bankroll (user 2026-09-10: "please remove my money from public
    view ... dont show profits").

    WHAT SURVIVES: whether a bet WON. That is the plan's hit record, not a
    balance, and the panel's bet strip is built from it. What goes is anything
    denominated in dollars, plus `kelly` itself -- keeping the fraction beside
    a stake is what made the division possible, so neither side of it is
    published now.

    Applied at the write, not at the computation, so the run itself still
    scores in full and only the artifact is thinned. Note the consequence:
    history is reloaded FROM this file, so redacted days cannot be re-totalled
    later. That is intended -- the figure is not wanted.
    """
    rec = doc.get('record') or {}
    rec.pop('money', None)
    # THE REAL LEDGER NEVER LEAVES. record['real'] is settled fills -- real
    # contracts, real staked, real P&L, and a per-trade recent list. It is
    # absent from a file only when nothing has settled yet, so its absence is
    # never evidence that it is safe.
    rec.pop('real', None)
    # execution keeps its aggregates (hit rate against the plan, slippage in
    # cents, delay in minutes -- all execution QUALITY, no money) but not the
    # per-fill rows, which carry `contracts`.
    ex = rec.get('execution')
    if isinstance(ex, dict):
        ex.pop('recent', None)
    d = rec.get('discipline')
    if isinstance(d, dict):
        for k in ('fills_pl', 'fills_staked', 'plan_ret', 'plan_wins'):
            d.pop(k, None)
        for row in (d.get('by_day') or []):
            for k in ('fills_pl', 'fills_staked', 'plan_ret'):
                row.pop(k, None)
        if not any(k for k in d if k != 'by_day'):
            rec.pop('discipline', None)

    def _strip_grade(g):
        if isinstance(g, dict):
            g.pop('staked', None); g.pop('pl', None)

    def _strip_bet(b):
        if isinstance(b, dict):
            b.pop('kelly', None)      # staked/kelly was the division
            b.pop('size', None)

    for h in (doc.get('history') or []):
        _strip_grade(h.get('bet_result'))
        _strip_grade(h.get('eve_result'))
        for g in (h.get('book_results') or []):
            _strip_grade(g)
        for leg in ('lock', 'eve', 'final'):
            blk = h.get(leg)
            if isinstance(blk, dict):
                _strip_bet(blk.get('bet'))
                _strip_bet(blk.get('shadow'))
                for b in (blk.get('book') or []):
                    _strip_bet(b)
        h.pop('plan_ret', None)

    t = doc.get('today') or {}
    for leg in ('locked', 'tomorrow', 'eve', 'final'):
        blk = t.get(leg)
        if isinstance(blk, dict):
            _strip_bet(blk.get('bet'))
            _strip_bet(blk.get('shadow'))
            for b in (blk.get('book') or []):
                _strip_bet(b)
    _strip_bet(t.get('shadow_bet'))

    # book_value() sizes its fills as (bankroll * f) / cost, so `stake` and
    # `ev` are dollars off the same real balance. They read 0.00 on a day with
    # nothing tradable, which is exactly why they are easy to miss. `n`, the
    # number of lines, carries no money and stays.
    def _strip_take(tk):
        if isinstance(tk, dict):
            for k in ('stake', 'raw_stake', 'ev', 'raw_ev'):
                tk.pop(k, None)
    _strip_take(doc.get('take'))
    _strip_take(t.get('take'))
    for m in (doc.get('markets') or []):
        if isinstance(m, dict):
            _strip_take(m.get('take'))
    return doc


def grade_bet(bet, truth):
    """Profit on a $100 bankroll staked at quarter Kelly.  Cost is price plus
    fee; a winning contract pays $1, a losing one pays nothing."""
    if not bet or truth is None:
        return None
    won = (bet['label'] == truth) if bet['dir'] == 'for' else (bet['label'] != truth)
    # A REDACTED BET STILL GETS GRADED. redact_money strips `kelly` at the write
    # and history is reloaded from that file, so every lock is kelly-less by the
    # time its day settles. Returning None here left 2026-09-10 unscored and the
    # print below crashed the NY bake all of 09-11. The hit record needs no money.
    if not bet.get('kelly'):
        return {'won': won}
    cost = bet['price'] + bet['fee']
    stake = BANKROLL * bet['kelly']
    return {'won': won, 'staked': round(stake, 2),
            'pl': round(stake * ((1 - cost) / cost) if won else -stake, 2)}


def measure_offset(cfg, obh, daily, h0_of):
    """How far the hourly stream reads BELOW the day's true max, for this
    station specifically.

    The routine METAR misses the intra-hour peak, so a running max built from it
    reads low -- but by how much depends on the station's reporting cadence and
    its diurnal curve, which are not the same in Los Angeles as in Central Park.
    These were fitted once on NYC and applied to all seven cities, which is
    exactly the kind of borrowed constant that quietly costs accuracy.

    Direct measurement, not a fit: for each completed day, the published daily
    max minus the max of the hourly readings. Returns (mean, sd, n), or None
    when there is not enough history to be worth trusting.
    """
    gaps = []
    for k, hrs in obh.items():
        a = daily.get(k)
        if a is None or not hrs:
            continue
        try:
            h0 = h0_of(k)
        except Exception:
            continue
        vals = [v for h, v in hrs.items() if h >= h0]
        if len(vals) < 18:            # a day with big holes says nothing
            continue
        g = a - max(vals)
        if -3.0 < g < 5.0:            # a gap outside this is a data fault
            gaps.append(g)
    if len(gaps) < 40:
        return None
    return (round(statistics.mean(gaps), 3),
            round(max(0.20, statistics.pstdev(gaps)), 3),
            len(gaps))


TICKER_CACHE = {}


_STUDY = []


def measured_calib(cfg):
    """price_study.py's said-vs-happened bands for this market (or the pool)."""
    measured_hours(cfg)
    d = _STUDY[0] if _STUDY else None
    if not d:
        return None
    # A CITY BAND UNDER 150 ROWS TAKES THE POOLED HAIRCUT (2026-09-07). The
    # per-market tables existed for every city, so the pooled table -- which
    # already carried the long-shot haircuts (0.1: 5 pts, 0.2: 10, 0.3: 6) --
    # was never read, and the bands that lose money (outcomes we call 20-35%
    # land 0-20% in every city) went unprotected because none had 150 rows.
    pool = d.get('calib') or {}
    mine = (d.get('calib_by_market') or {}).get(cfg['key']) or {}
    out = dict(pool)
    for k, b in mine.items():
        if (b.get('n') or 0) >= 150:
            out[k] = b
    return out or None


_CALIB = {}

# THE CALIBRATION SHADOW (2026-10-12, user: "start on the calibration fix"). Over the 103 scored noon ladders the
# favourite said 65% and landed 71%, the runner-up said 28% and landed 22%, the tails were right. Moving a share of
# the runner-up's probability to the favourite fixes that IN SAMPLE (k=0.1-0.2 better on Brier and log loss in every
# slice), but leave-one-day-out it LOSES (Brier .413 vs .408, log loss .716 vs .712): the days that pull k down are
# the misses, where the shift costs most. So it is not applied. It rides beside every lock as ladder[].cal and the
# report scores it against the real call on the same days (report.py, 'calib_shadow'); it goes live only if it wins
# forward on both scores.
CALIB_SHADOW_K = 0.15


def calib_shadow(ps):
    if len(ps) < 2:
        return list(ps)
    order = sorted(range(len(ps)), key=lambda i: -ps[i])
    q = list(ps); m = q[order[1]] * CALIB_SHADOW_K
    q[order[1]] -= m; q[order[0]] += m
    return q


def q_sized(q, cfg=None):
    """The probability Kelly is sized from: q, less the measured haircut of its
    band when that band has enough rows and says more than happens. Inert
    until the data exists (see price_study.calibration_bands)."""
    cal = _CALIB.get((cfg or {}).get('key')) if cfg else None
    if not cal:
        return q
    b = cal.get('%.1f' % min(int(q * 10) / 10.0, 0.9)) or {}
    return max(0.0, q - (b.get('haircut') or 0.0))


def measured_blend(cfg, hour):
    """Weight on our probability against the market's for this hour (price_study
    blend_by_market), or None before the study has it."""
    if not _STUDY:
        measured_hours(cfg)
    d = _STUDY[0] if _STUDY else None
    if not d:
        return None
    e = ((d.get('blend_by_market') or {}).get(cfg['key']) or {}).get(str(int(hour)))
    return e.get('w') if e else None


def measured_exit(cfg):
    """price_study.py's hold-versus-close measurement, this market's own if it
    has one, else the pool. The panel quotes it beside an open position."""
    measured_hours(cfg)                     # loads the study file once
    d = _STUDY[0] if _STUDY else None
    if not d:
        return None
    return (d.get('exit_by_market') or {}).get(cfg['key']) or d.get('exit')


def measured_hours(cfg):
    """The hourly curve from price_study.py, this market's own if it has one.

    Replaces an ASSUMED timing story with a measured one. The panel used to say
    "bet in the morning" because our accuracy is flat and prices were assumed to
    harden; this is what betting at each hour actually returned.
    """
    if not _STUDY:
        f = os.path.join(HERE, 'price_study.json')
        try:
            with open(f) as fh:
                _STUDY.append(json.load(fh))
        except Exception:
            _STUDY.append(None)
    d = _STUDY[0]
    if not d:
        return None
    cur = (d.get('by_market') or {}).get(cfg['key']) or d.get('pooled')
    # THE SEASON'S OWN CURVE, once it has twenty days at 11 AM (2026-09-13).
    # The window was measured on summer rows; the afternoon table says autumn
    # decides an hour earlier in New York and two hours later in the desert.
    try:
        se = {12: 'DJF', 1: 'DJF', 2: 'DJF', 3: 'MAM', 4: 'MAM', 5: 'MAM', 6: 'JJA',
              7: 'JJA', 8: 'JJA', 9: 'SON', 10: 'SON', 11: 'SON'}[local_now(cfg).month]
        sc = ((d.get('by_market_season') or {}).get(cfg['key']) or {}).get(se)
        if sc and any(e.get('h') == 11 and (e.get('days') or 0) >= 20 for e in sc):
            cur = sc
    except Exception:
        pass
    if not cur:
        return None
    out = []
    for e in cur:
        if e.get('ret') is None:
            continue
        out.append({'h': e['h'], 'ret': e['ret'], 'winrate': e.get('winrate'),
                    'pool': e.get('pool'),
                    'bets': e.get('bets'), 'ours': e.get('ours_brier'),
                    'mkt': e.get('mkt_brier'), 'days': e.get('days'),
                    # kept so the old chart still has something to draw
                    'acc': int(round(100 * (e.get('winrate') or 0))),
                    'sd': SD_FALLBACK.get(e['h'])})
    return out or None


LIVE_HOURS_MIN_DAYS = 30


def live_hours_curve(cfg):
    """The LIVE hour curve (live_hours.py: the trail's own ladders at the quotes of the hour, graded), in the shape the
    sheet draws, once it rests on LIVE_HOURS_MIN_DAYS days; else None and the replay curve stands."""
    try:
        d = json.load(open(os.path.join(HERE, 'live_hours.json')))
    except Exception:
        return None
    c = (d.get('cities') or {}).get(cfg['key']) or {}
    if (c.get('days') or 0) < LIVE_HOURS_MIN_DAYS:
        return None
    out = [{'h': e['h'], 'ret': e['ret'], 'winrate': e.get('winrate'), 'bets': e.get('bets'), 'se': e.get('se'),
            'pool': e.get('pool'), 'days': c['days'],
            'acc': int(round(100 * (e.get('winrate') or 0))), 'sd': SD_FALLBACK.get(e['h'])}
           for e in (c.get('by_hour') or []) if e.get('ret') is not None]
    return out or None


def measured_emp_w(cfg, hour, binding=False):
    """THE AFTERNOON BLEND'S WEIGHT, measured nightly (price_study.afternoon_blend):
    for this city and hour, the weight on the empirical climb distribution that
    scored best on the real settled ladders -- taken only when the court had
    twenty days and the gain was real (>= 0.005 Brier). Zero otherwise, so the
    ladder is the plain forecast until the study has spoken. First measured on
    the archive 2026-09-13: .25-.5 from 2 PM cut Brier 5-9% on both halves."""
    if not _STUDY:
        measured_hours(cfg)
    d = _STUDY[0] if _STUDY else None
    cell = ((d or {}).get('afternoon_blend') or {}).get(cfg['key']) or {}
    # a binding afternoon reads its own ruling (price_study 'bind', 2026-10-22)
    row = ((cell.get('bind') or {}) if binding else cell).get(str(hour))
    if not row or (row.get('n') or 0) < 20 or (row.get('gain') or 0) < 0.005:
        return 0.0
    try:
        return max(0.0, min(0.75, float(row.get('best_w') or 0.0)))
    except Exception:
        return 0.0


def compose_review(cfg, hist, obh, cli, fills_by_day, now, record=None):
    """The latest settled day's takeaways, as short lines with a lesson each."""
    tkey = now.date().isoformat()
    cands = sorted(k for k, h in hist.items()
                   if k < tkey and h.get('actual') is not None and h.get('lock'))
    if not cands:
        return None
    k = cands[-1]
    h = hist[k]
    lk = h['lock']
    a = float(h['actual'])
    final = (h.get('truth_source') == 'settlement')
    L = []
    c = (cli or {}).get(k) or {}
    at = c.get('at')
    hit = bool(h.get('hit'))
    err = h.get('err')
    # 1. the outcome against the noon lean
    L.append('Settled <b>%.0f\u00B0</b>%s, in <b>%s</b>. The noon lean was <b>%s</b> at %.0f%% \u2014 %s%s.' % (
        a, (' at ' + at) if at else '', h.get('actual_bracket') or '?', lk.get('pick') or '?', 100 * (lk.get('p') or 0),
        '<b style="color:#2fbfa8;">held</b>' if hit else '<b style="color:#f2833f;">missed</b>',
        (' (forecast %.1f, off by %.1f\u00B0)' % (lk['pred'], abs(err))) if (err is not None and lk.get('pred') is not None) else ''))
    # 2. the market at noon
    mp, mh = lk.get('market_pick'), h.get('market_hit')
    if mp:
        if mp == lk.get('pick'):
            L.append('The market agreed at noon (%s at %.0f%%)%s.' % (mp, 100 * (lk.get('market_p') or 0),
                     ' and both were right' if hit else ' and both were wrong'))
        else:
            L.append('The market disagreed at noon, on <b>%s</b> \u2014 %s. Morning disagreements have favored the forecast in the record; afternoon ones favor the market.' % (
                mp, 'the market was right' if mh else ('we were right' if hit else 'neither was right')))
    # 3. where the day was decided, and what the hourly stream showed
    hrs = obh.get(k) or {}
    hmax = max(hrs.values()) if hrs else None
    six_txt = ''
    # the six-hourly group is the 17:51Z observation everywhere, so its local
    # clock follows the city's zone: 1:51 PM ET, 12:51 PM CT, 10:51 AM PT
    try:
        _off = int(round(now.utcoffset().total_seconds() / 3600)) if now.utcoffset() is not None else -4
    except Exception:
        _off = -4
    six_h = (17 + _off) % 24
    six_lbl = '%d:51 %s' % ((six_h % 12) or 12, 'AM' if six_h < 12 else 'PM')
    if at:
        try:
            t = datetime.datetime.strptime(str(at).replace(' ', ''), '%I:%M%p')
            late = (t.hour * 60 + t.minute) > (six_h * 60 + 51)
            six_txt = (' \u2014 after the %s six-hour group' if late else ' \u2014 inside the %s six-hour group') % six_lbl
        except ValueError:
            pass
    if hmax is not None:
        gap = a - hmax
        L.append('The high was set%s%s; the hourly reports topped out at %.0f\u00B0%s.' % (
            (' at ' + at) if at else '', six_txt, hmax,
            (', <b>%.0f\u00B0 under the settlement</b> \u2014 a peak between reports that the 5-minute feed or a corroborated TWC maximum would have seen' % gap) if gap >= 1 else ''))
    elif at:
        L.append('The high was set at %s%s.' % (at, six_txt))
    # 4. the official forecasts
    pub = h.get('published') or {}
    fc = []
    if pub.get('twc') is not None:
        fc.append('TWC %.0f (off %.0f)' % (pub['twc'], abs(pub['twc'] - a)))
    if pub.get('nws') is not None:
        fc.append('NWS %.0f (off %.0f)' % (pub['nws'], abs(pub['nws'] - a)))
    if fc:
        L.append('Morning forecasts: ' + ', '.join(fc) + '; ours %.1f (off %.1f).' % (lk.get('pred') or 0, abs((lk.get('pred') or 0) - a)))
    # 5. the plan and the fills
    br = h.get('book_results') or []
    if br:
        won = sum(1 for b in br if b.get('won'))
        L.append('The noon book: %d of %d lines paid%s.' % (won, len(br),
                 (', <b>%+.2f per $1</b> held to settlement' % h['plan_ret']) if h.get('plan_ret') is not None else ''))
    elif h.get('bet_result'):
        b = h['bet_result']
        L.append('The noon bet %s (%+.2f on $%.2f).' % ('paid' if b.get('won') else 'lost', b.get('pl', 0), b.get('staked', 0)))
    f = (fills_by_day or {}).get(k)
    if f and f.get('staked'):
        # no dollars: record.review is published, redact_money never sees prose
        L.append('Real fills that day <b>%s</b>.' % ('came out ahead' if f['pl'] >= 0 else 'lost'))
        if h.get('plan_ret') is not None and h['plan_ret'] > 0 and f['pl'] < 0:
            L.append('<b>Lesson:</b> the plan paid and the fills did not \u2014 the loss came from stepping off the plan, not from the forecast.')
    # 6. the model lesson
    if err is not None:
        if abs(err) >= 1.0:
            L.append('<b>Lesson:</b> the runs ran %s by %.1f\u00B0; the %s bias window pulls that in from tomorrow.' % (
                'cold' if err < 0 else 'warm', abs(err), 'recency-weighted' if cfg.get('bias_hl') else ('%d-day' % BIAS_K)))
        elif not hit:
            L.append('<b>Lesson:</b> the forecast was within a degree and still missed the range \u2014 a rounding-line day; the plan\u2019s coin-flip warning is the right read on those.')
        else:
            L.append('<b>Lesson:</b> the forecast was within %.1f\u00B0 and the range held; nothing to change.' % abs(err))
    day = [x for x in L if not x.startswith('<b>Lesson:</b>')]
    lessons = [x.replace('<b>Lesson:</b> ', '') for x in L if x.startswith('<b>Lesson:</b>')]
    lessons = [x[:1].upper() + x[1:] for x in lessons]
    return {'date': k, 'final': final, 'lines': L, 'day': day, 'lessons': lessons,
            'run': compose_run_review(cfg, record or {}),
            'built': now.strftime('%Y-%m-%dT%H:%M')}


def compose_run_review(cfg, record):
    """THE LONG VIEW, in words: what the settled record says about the
    system and what it changes. Read by the panel beside the day's review
    (user, 2026-09-06: "longterm and shortterm reviews and reflection").
    Every line is a measured thing from `record`, never an opinion."""
    R = []
    bt = record.get('backtest') or {}
    lv = record.get('live') or {}
    # the tiles already carry the hit counts; these lines say what the counts
    # do not: a bias the runs carry, and a live record parting from the backtest
    if bt.get('n') and abs(bt.get('bias') or 0) >= 0.2:
        R.append('The runs read <b>%.2f\u00B0 %s</b> on average over %d settled days; the bias window takes it out.' % (
            abs(bt['bias']), 'warm' if bt['bias'] > 0 else 'cold', bt['n']))
    if lv.get('n', 0) >= 2 and bt.get('n'):
        exp = bt.get('hits', 0) / float(bt['n'])
        got = lv.get('hits', 0) / float(lv['n'])
        if got < exp - 0.2:
            R.append('Live is running behind the record: <b>%d of %d</b> right against %d%% expected, mean miss %.2f\u00B0 \u2014 the grade and the stake are cut in half until it recovers.' % (
                lv.get('hits', 0), lv['n'], round(100 * exp), lv.get('mae') or 0))
        elif lv['n'] >= 5 and got > exp + 0.15:
            R.append('Live is running ahead of the record: <b>%d of %d</b> right against %d%% expected.' % (
                lv.get('hits', 0), lv['n'], round(100 * exp)))
    cal = record.get('calibration') or {}
    bins = cal.get('bins') or []
    if cal.get('gap') is not None and bins:
        tot = sum(b['n'] for b in bins) or 1
        signed = sum(b['n'] * (b['said'] - b['happened']) for b in bins) / tot
        if abs(signed) > 0.01:
            R.append('The stated odds run <b>%s</b>%s.' % (
                'a little high' if signed > 0 else 'a little low',
                ' \u2014 confident calls are landing more often than they are priced, so the plan under-sizes them' if signed < 0
                else ' \u2014 the plan sizes on the stated odds, so a high reading is money bet that is not there'))
    D = record.get('discipline') or {}
    mn = record.get('money') or {}
    if D.get('days') and D.get('plan_ret') is not None:
        line = 'The noon plan held to settlement returned <b>%+.2f per $1</b> over %d days (%d won).' % (D['plan_ret'], D['days'], D.get('plan_wins', 0))
        if mn.get('n'):
            # the dollar figure is gone -- this line is published (redact_money)
            if D['plan_ret'] > 0 and mn['pl'] < 0:
                line += ' The gap between the two is discipline, not forecasting: the plan pays when it is left alone.'
        R.append(line)
    lh = record.get('live_hours') or {}
    if lh:
        hs = sorted(int(h) for h in lh)
        ok = sum(lh[str(h)][0] for h in hs); tot = sum(lh[str(h)][1] for h in hs)
        worst = min(hs, key=lambda h: (lh[str(h)][0] / lh[str(h)][1]) if lh[str(h)][1] else 1)
        wr = lh[str(worst)]
        # name the weak hour only when the hours actually differ
        weak = (tot and wr[1] and wr[0] < wr[1] and ok > 0 and (wr[0] / wr[1]) < (ok / tot) - 0.05)
        if weak:
            R.append('The live lean is weakest at <b>%d %s</b> (%d of %d), so a bet placed then leans on less.' % (
                (worst % 12) or 12, 'AM' if worst < 12 else 'PM', wr[0], wr[1]))
    pub = record.get('published') or {}
    if pub.get('n', 0) >= 5:
        parts = []
        for key, name in (('ours', 'ours'), ('twc', 'TWC'), ('nws', 'NWS')):
            o = pub.get(key) or {}
            if o.get('mae') is not None:
                parts.append('%s %.2f\u00B0' % (name, o['mae']))
        if parts:
            R.append('Morning forecasts over %d days, mean miss: %s.' % (pub['n'], ', '.join(parts)))
    vm = record.get('vs_market') or {}
    if vm.get('n', 0) >= 3:
        R.append('Head to head at noon over %d priced days: ours %d, the market %d.' % (vm['n'], vm.get('ours', 0), vm.get('market', 0)))
    # the stated odds beside what happened, live days only, ours and the
    # market's on the same days: the sentence that tells a hard week from a
    # broken model (see tally). Under five days it is noise, and says nothing.
    lv = record.get('live') or {}
    if lv.get('n', 0) >= 5 and lv.get('said') is not None:
        s_ = 'Live, we said %d%% and hit %d%%' % (round(100 * lv['said']), round(100.0 * lv['hits'] / lv['n']))
        if lv.get('market_n') and lv.get('market_said') is not None:
            s_ += '; the market said %d%% and hit %d%% on the same days' % (
                round(100 * lv['market_said']), round(100.0 * lv['market_hits'] / lv['market_n']))
        gap = lv['said'] - lv['hits'] / float(lv['n'])
        word = lambda g: ('calibrated' if abs(g) < 0.08 else
                          ('overconfident' if g > 0 else 'underconfident') + ' by %d points' % round(abs(100 * g)))
        s_ += ' \u2014 '
        if lv.get('market_n') and lv.get('market_said') is not None:
            mw = word(lv['market_said'] - lv['market_hits'] / float(lv['market_n']))
            s_ += ('both calibrated' if word(gap) == mw == 'calibrated'
                   else '%s, the market %s' % (word(gap), mw))
        else:
            s_ += word(gap)
        R.append(s_ + '.')
    # THE SHAPE OF THE ODDS (2026-11-01): the rungs we rate 10-30% land about half as often as said, the ones we rate
    # 60-80% more often -- a ladder too flat in the middle, which no court has yet fixed. Said here so it stays watched.
    cb = (record.get('calibration') or {}).get('bins') or []
    lo_ = [b for b in cb if b.get('lo') in (0.1, 0.2) and b.get('n')]
    hi_ = [b for b in cb if b.get('lo') in (0.6, 0.7) and b.get('n')]
    if sum(b['n'] for b in lo_) >= 30 and sum(b['n'] for b in hi_) >= 20:
        wavg = lambda bs, k: sum(b[k] * b['n'] for b in bs) / float(sum(b['n'] for b in bs))
        ls, lh, hs, hh = wavg(lo_, 'said'), wavg(lo_, 'happened'), wavg(hi_, 'said'), wavg(hi_, 'happened')
        shape = ('the middle rungs carry too much and the top too little' if (lh < 0.7 * ls and hh > 1.1 * hs)
                 else 'the top rung is under-rated' if hh > 1.1 * hs else 'the shape holds')
        R.append('By rung: ranges we rate 10-30%% have landed %d%% of the time, ranges we rate 60-80%% %d%% -- %s.'
                 % (round(100 * lh), round(100 * hh), shape))
    return R


TRAIL_URL = 'https://cdn.bluishvoid.com/kalshi/trail/%s_%s.jsonl'
_TRAIL_CACHE = {}
def trail_rows(key, day):
    """the day's bake rows from R2 (see trail_row), or [] before the trail existed"""
    k = (key, day)
    if k in _TRAIL_CACHE:
        return _TRAIL_CACHE[k]
    rows = []
    try:
        # ?t= per 5 minutes: the cdn edge holds each day's file from its first read (age 172880 s on 11-02),
        # ignoring max-age=120, so an unbusted read of a finished day got the 06:00 ET copy (73 of ~290 rows)
        req = urllib.request.Request(TRAIL_URL % (key, day) + '?t=%d' % (time.time() // 300), headers={'User-Agent': 'bluishvoid.com bake'})
        txt = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'replace')
        for line in txt.splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        rows.sort(key=lambda r: r.get('t') or '')
    except Exception:
        rows = []
    _TRAIL_CACHE[k] = rows
    return rows


def execution_score(cfg, fills, label_of):
    """EXECUTION AGAINST THE PLAN (2026-09-07): each fill matched to the bake that
    was on screen when it was struck. Was it the plan's line, what did the plan
    say to pay, how long after the plan first showed it was it placed. Only fills
    since the trail began can be scored; older ones are simply not counted."""
    out = []
    for t in fills:
        at = t.get('at')
        if not at or not t.get('date'):
            continue
        rows = trail_rows(cfg['key'], t['date'])
        if not rows:
            continue
        T = str(at)[:19].replace('T', ' ')
        before = [r for r in rows if (r.get('t') or '')[:19].replace('T', ' ') <= T]
        if not before:
            continue
        row = before[-1]
        b = row.get('bet')
        lab = label_of(t['lo'], t['hi'])
        dirn = 'against' if t['side'] == 'no' else 'for'
        in_plan = bool(b and b.get('label') == lab and b.get('dir') == dirn)
        first = next((r for r in rows if r.get('bet') and r['bet'].get('label') == lab and r['bet'].get('dir') == dirn), None)
        delay = None
        if first:
            try:
                t0 = datetime.datetime.strptime((first['t'] or '')[:19], '%Y-%m-%dT%H:%M:%S')
                t1 = datetime.datetime.strptime(T, '%Y-%m-%d %H:%M:%S')
                delay = round((t1 - t0).total_seconds() / 60)
            except Exception:
                delay = None
        out.append({'date': t['date'], 'at': at, 'side': t['side'], 'label': lab, 'price': t['price'],
                    'contracts': t.get('contracts'), 'in_plan': in_plan,
                    'plan_price': (b.get('price') if in_plan else None),
                    'slip_c': (round(100 * (t['price'] - b['price']), 1) if in_plan and b.get('price') is not None else None),
                    'delay_min': delay, 'bake_at': row.get('lt')})
    if not out:
        return None
    sl = [x['slip_c'] for x in out if x['slip_c'] is not None]
    dl = [x['delay_min'] for x in out if x['delay_min'] is not None]
    return {'n': len(out), 'in_plan': sum(1 for x in out if x['in_plan']),
            'slip_mean_c': round(statistics.mean(sl), 1) if sl else None,
            'delay_median_min': int(statistics.median(dl)) if dl else None,
            'recent': out[-6:]}


def trail_row(doc, now):
    """THE BAKE TRAIL (2026-09-07): one compact row per bake per city -- what the
    sheet said (bet, price, size, grade inputs), what was on offer (every rung's
    ask and depth), and what the readings were (hourly max, 5-minute sensor, TWC,
    six-hour group) with their clocks. Appended locally per day; the workflow
    appends the day's file to R2 (kalshi/trail/<key>_<date>.jsonl, public on the
    cdn). Mids can be rebuilt from Kalshi's candles later; depth and the plan
    cannot, which is why this exists. No bankroll figures in here."""
    T = doc.get('today') or {}
    b = T.get('bet') or None
    tm = T.get('tomorrow') or {}
    o5 = T.get('own5_row') or {}
    pk = T.get('peak_done') or {}
    return {
        't': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'lt': now.strftime('%H:%M'), 'date': T.get('date'), 'k': doc.get('key') or T.get('key'),
        'pred': T.get('pred'), 'sd': round(T.get('sd') or 0, 3), 'p': T.get('p'), 'pick': T.get('pick'),
        'mpick': T.get('market_pick'), 'mp': T.get('market_p'), 'agree': T.get('agree'),
        'bet': ({'dir': b['dir'], 'label': b['label'], 'price': b['price'], 'ev': b['ev'], 'q': b.get('q'),
                 'kelly': b.get('kelly'), 'size': b.get('size')} if b else None),
        # the bet the edge court is withholding, and its ruling (absent on rows from before 2026-09-27)
        'sbet': ((lambda sb: {'dir': sb['dir'], 'label': sb['label'], 'price': sb['price'], 'ev': sb['ev'], 'q': sb.get('q')}
                  if sb else None)(T.get('shadow_bet'))),
        'gate': (lambda g: ({'open': g.get('open'), 'n': g.get('n'), 'ret': g.get('ret')} if g else None))(T.get('edge_gate')),
        'locked': bool(T.get('locked')), 'over': bool(T.get('day_over')), 'decided': bool(T.get('day_decided')),
        'blend_w': T.get('blend_w'), 'peak_p': pk.get('p') if isinstance(pk, dict) else None,
        'obs': {'hmax': T.get('obs_so_far'), 'now': T.get('now_temp'), 'now_at': T.get('now_at'),
                'own5': T.get('own5_max'), 'own5_last': o5.get('last') if isinstance(o5, dict) else None,
                'own5_at': o5.get('at') if isinstance(o5, dict) else None,
                'twc': T.get('twc_max'), 'twc_now': T.get('twc_now'), 'twc_corr': bool(T.get('twc_corroborated')),
                'apt': T.get('apt_max'), 'six': T.get('six_max'), 'six_win': T.get('six_window'),
                'cli': T.get('cli_max'), 'cli_at': T.get('cli_at'), 'cli_final': bool(T.get('cli_final')),
                'dsm': (T.get('dsm') or {}).get('max'), 'dsm_asof': (T.get('dsm') or {}).get('asof'),
                'manh': (T.get('manh') or {}).get('now'), 'manh_max': (T.get('manh') or {}).get('max'),
                'manh_adj': (T.get('manh') or {}).get('adj')},
        'models': T.get('models') or None,
        'rg': T.get('regime') or None,
        'ladder': [[r.get('label'), r.get('ask'), r.get('ysize'), r.get('nask'), r.get('nsize'), r.get('market'), r.get('ours')]
                   for r in (T.get('ladder') or [])],
        'tom': ({'pick': tm.get('pick'), 'p': tm.get('p'), 'pred': tm.get('pred'),
                 'bet': ({'dir': tm['bet']['dir'], 'label': tm['bet']['label'], 'price': tm['bet']['price'], 'ev': tm['bet']['ev']} if tm.get('bet') else None)}
                if tm else None),
    }


# THE TUNABLE CONSTANTS (2026-09-07). Three module-level knobs the weekly
# tuner may now set PER CITY: cfg['_globals'] carries them, run_market puts
# them in force for that city's run and restores them after, and every lock
# stamps them in params. Their typed values remain the defaults.
TUNABLE_GLOBALS = {'bias_k': 'BIAS_K', 'swing_damp': 'SWING_DAMP', 'sd_floor': 'SD_FLOOR'}


def apply_globals(cfg):
    saved = {}
    for k, name in TUNABLE_GLOBALS.items():
        if k in (cfg.get('_globals') or {}) and cfg['_globals'][k] is not None:
            saved[name] = globals()[name]
            globals()[name] = type(globals()[name])(cfg['_globals'][k])
    return saved


def restore_globals(saved):
    for name, v in saved.items():
        globals()[name] = v


# THE PUBLIC-FORECAST PULL (2026-11-01, user: "wire it into the tuner"). The model's de-bias takes each run's trailing
# warm error off it -- about 1.7 degF in New York all autumn -- and on the days the runs were NOT warm that left us 2-4
# degF under both NWS and NBM, which were right: 4 of 10 on 10-13..10-22, our noon pred 1.0 cold while NWS ran +0.05.
# So when the morning NWS forecast and NBM's day-ahead peak (their mean; NWS required) sit more than PUB_PULL_T above
# our forecast, the forecast moves up pub_pull x the excess. It never pulls down. Backtested on the 58 live NY locks
# (09-04..10-31): w 0.5 -> Brier .516 -> .480, hits 39 -> 42, both halves; a constant warm shift does no better than
# .508; shuffled gaps matched it in 6 of 500; picked walk-forward from earlier days only, .473 -> .439.
# Default 0 (off): only the live pull court in tune.py turns it on, from the live locks, and the replays cannot see a
# morning NWS forecast, so the search never tries it.
PUB_PULL_T = 1.5


def pub_pull_lift(w, pf, nws, nbm):
    """-> degF to add to forecast `pf` (0 when off, NWS missing, or within PUB_PULL_T)"""
    if not w or pf is None or nws is None:
        return 0.0
    ref = (nws + nbm) / 2.0 if nbm is not None else nws
    return max(0.0, float(w) * (ref - pf - PUB_PULL_T))


# THE MARKET PULL (2026-11-01, user: "i really want to see progress on kalshi"). At the noon lock the market's implied
# mean high beats our centre (MAE 0.85 vs 0.97 on the 58 live days) and the two miss in opposite directions: ours
# 0.51 cold, the market's 0.41 warm, in both halves and in both months. The average of the two misses 0.74 with no
# bias. Replayed through the lock's own ladder (its sd, the floor cut), a centre of (1 - w) ours + w market gives
# Brier .515 -> .424 and 39 -> 43 top-bracket hits at w .65, winning both halves; the market's own ladder scored
# .426 / 42. It costs bets: the noon bets the edge rules name fall from 38 to 18 at .65 (28 at .35), their returns
# too few to tell apart. The centre moves toward the market, never below the floor, never on a binding day; the
# ladder keeps our shape. Default 0 (off): only the live market court in tune.py sets it, from the live locks.
def market_centre(rows):
    """The market's implied mean high from the rungs' mids, or None when the quotes carry too little mass.
    Open-ended rungs count half a degree inside their edge, as the audit's replay did."""
    tot, acc = 0.0, 0.0
    for r in rows or []:
        m = r.get('mid')
        if m is None or m <= 0:
            continue
        lo, hi = r.get('lo'), r.get('hi')
        if lo is None and hi is None:
            continue
        c = (hi - 0.5) if lo is None else (lo + 0.5) if hi is None else (lo + hi) / 2.0
        tot += m
        acc += m * c
    return (acc / tot) if tot >= 0.5 else None


def mkt_pull_shift(w, pred, mk, floor):
    """-> degF to add to `pred` (0 when off or no market centre); the result never sits under the floor"""
    if not w or pred is None or mk is None:
        return 0.0
    new = (1.0 - float(w)) * pred + float(w) * mk
    if floor is not None:
        new = max(new, floor)
    return new - pred


# THE EVENING WEIGHT (2026-11-01). The market pull was judged at the noon lock, where 0.65 is right from 7 AM to
# 3 PM (it beats the market's own ladder at every one of those hours on the trail). From 5 PM the market is simply
# right: at 5 PM, 25 trail days, our recorded ladder scored Brier .197 / 20 hits, the market's .081 / 24, and the
# centre at full market weight .100 / 24 -- winning both halves at 5 and 6 PM, while 3-4 PM split. So from
# MKT_PM_HOUR the weight is `mkt_pull_pm`, judged by tune.py's evening court on the trail rows (hours 17-18); unset,
# the noon weight stands. It changes the sheet's evening odds, not a bet: none is named after 2 PM.
MKT_PM_HOUR = 17


# THE COLD-SEASON WEIGHT (2026-11-18, user: "do all 3, start with the first"). A study of this market over 1,684 New
# York days (Crosier, arXiv 2609.23969) found the market's lead over every public forecast is 10-16% from November to
# June and 1-4% from July to October. Our live noon locks say the same on what little they hold: on non-binding locks
# the pull did nothing in September (Brier .56 -> .54 at any weight), was best at .5-.65 in October (.357; .465 at
# 1.0), and in November is best at 1.0 (.230 at .65 -> .149, 7 -> 8 of 8). So the months in MKT_COLD_MONTHS have their
# own knob, `mkt_pull_cold`, judged by tune.py's cold court on those months' non-binding locks; unset, mkt_pull stands.
MKT_COLD_MONTHS = (11, 12, 1, 2, 3, 4, 5, 6)
# FROM 11 AM ONLY (2026-11-18, the same day). The cold court judges NOON locks, and the weight it set was running at
# every hour before 5 PM. On the bake trail's November mornings (forecast still above the reading) the full weight
# is not what 8-10 AM wants: Brier at .65 / 1.0 -- 8 AM .465 / .474 (13 days), 9 AM .480 / .497, 10 AM .417 / .435,
# 11 AM .349 / .349, noon .174 / .157. (October wants .35-.65 at every hour: 1.0 costs .09-.15.) Before
# MKT_COLD_FROM the noon weight mkt_pull stands, which is also where the sheet's morning bets are named.
MKT_COLD_FROM = 11


# THE FAST-MORNING WEIGHT (2026-11-18, user: "yes build it and let the court rule"). A morning is FAST when the park
# climbed MKT_FAST_CLIMB F or more over the MKT_FAST_HOURS before the hour (11-18: 51 at 9, 59 at noon; the lock said
# 62-63 at 84% and the 1:51 PM report took 64-65). Those are the hard mornings: 36 of 91 non-binding noon locks, the
# pick right on 58% against ~80% on the slower ones, error 1.47 F against a stated 1.12. A wider spread on them was
# tried first and made every score worse (the misses are one-sided, warm). The market pull is what moves them: on
# the live locks, no pull .727 / 13 of 26, pull .8 .531 / 17. But set beside the season the climb says less: a flat
# .65 scores Brier .4100 on the 58 live non-binding locks, "fast -> .8" .4062, "November -> 1.0" .3988, and inside
# September and October the fast mornings do not want more than .65. So the season keeps its knob and comes first;
# `mkt_pull_fast` covers a fast morning outside MKT_COLD_MONTHS, judged by tune.py's fast court; unset, mkt_pull stands.
MKT_FAST_CLIMB, MKT_FAST_HOURS = 6.0, 3
# what THE CONTROL switches off (see the lock): the three pulls added 2026-11-18
BASE_OFF = {'mkt_pull_bind': 0.0, 'mkt_pull_cold': None, 'mkt_pull_fast': None}


def climb_of(oh, hour):
    """degF the station climbed over the MKT_FAST_HOURS before `hour` ({hour: degF} -> float), or None"""
    try:
        a, b = (oh or {}).get(hour), (oh or {}).get(hour - MKT_FAST_HOURS)
        return (float(a) - float(b)) if a is not None and b is not None else None
    except Exception:
        return None


def mkt_w(cfg, hour, month=None, climb=None):
    """the market pull's weight at `hour`: mkt_pull_pm from MKT_PM_HOUR when the evening court set one, else
    mkt_pull_cold in MKT_COLD_MONTHS when the cold court set one, else mkt_pull_fast on a fast morning when the fast
    court set one, else mkt_pull"""
    pm = cfg.get('mkt_pull_pm')
    if hour is not None and hour >= MKT_PM_HOUR and pm:
        return float(pm)
    cold = cfg.get('mkt_pull_cold')
    if month in MKT_COLD_MONTHS and cold and hour is not None and hour >= MKT_COLD_FROM:
        return float(cold)
    fast = cfg.get('mkt_pull_fast')
    if fast and climb is not None and climb >= MKT_FAST_CLIMB:
        return float(fast)
    return float(cfg.get('mkt_pull') or 0.0)


# THE BINDING-MORNING WEIGHT (2026-11-18, user: "add the court"). A lock is BINDING when the park has already read at or
# past what the runs forecast for the rest of the day: the centre is then the running high plus its offset, a narrow
# spread, and the market pull above is skipped. That class is the highs' weakest: 17 of 75 live noon locks (8 of the
# last 12, November's early peaks), ours right 12, the market 15, stated 83% and landed 71%, and two of the three
# misses since 11-02 were binding days that kept climbing (11-11, 11-14). Pulling them toward the market won the
# first half of the record and not the second, so it is NOT on: `mkt_pull_bind` starts at 0 and tune.py's binding
# court (live_bind_court) turns it on when it clears the same guardrails as the other pulls. It acts only before
# MKT_BIND_BEFORE (from 1 PM a binding hour has the climb table's blend) and never on a day with no forecast hour left.
MKT_BIND_BEFORE = 13


def mkt_bind_w(cfg, hour, over=False):
    """the market pull's weight on a binding hour: mkt_pull_bind before MKT_BIND_BEFORE, 0 otherwise"""
    if over or hour is None or hour >= MKT_BIND_BEFORE:
        return 0.0
    try:
        return float(cfg.get('mkt_pull_bind') or 0.0)
    except Exception:
        return 0.0


def tuner_summary(cfg):
    """What the nightly tuner has in force for this market and what its courts last said, for the sheet's TUNER row."""
    try:
        t = json.load(open(os.path.join(HERE, 'tuned.json')))
    except Exception:
        return None
    r = t.get(cfg['key']) or {}
    a = r.get('active') or {}
    if not a:
        return None
    lc = r.get('live_court') or {}
    nxt, asked = None, lc.get('asked')
    # the court's own ask is in its ruling text when a step is only waiting on the cooldown ("step to 1.25 waits")
    _m = re.search(r'step to ([\d.]+) waits', str(lc.get('why') or ''))
    if _m:
        asked = float(_m.group(1))
    if asked is not None and lc.get('ruled') is not None and abs(float(asked) - float(lc['ruled'])) > 1e-9 and lc.get('stepped_at'):
        try:
            nxt = (datetime.date.fromisoformat(lc['stepped_at']) + datetime.timedelta(days=7)).isoformat()
        except ValueError:
            nxt = None
    ladder = None
    try:
        kc = (json.load(open(os.path.join(HERE, 'kernel.json'))).get('cities') or {}).get(cfg['key']) or {}
        ladder = 'kernel' if kc.get('use') else 'normal'
    except Exception:
        pass
    return {'built': t.get('_built'), 'sd_mult': a.get('sd_mult'), 'sd_asked': asked, 'sd_next': nxt,
            'sd_stepped': lc.get('stepped_at'),
            'pub_pull': a.get('pub_pull', 0.0), 'pull_since': (r.get('pull_court') or {}).get('changed_at'),
            'mkt_pull': a.get('mkt_pull', 0.0), 'mkt_since': (r.get('mkt_court') or {}).get('changed_at'),
            'mkt_pull_pm': a.get('mkt_pull_pm'), 'pm_since': (r.get('pm_court') or {}).get('changed_at'),
            'mkt_pull_bind': a.get('mkt_pull_bind', 0.0), 'bind_n': (r.get('bind_court') or {}).get('n'),
            'bind_since': (r.get('bind_court') or {}).get('changed_at'),
            'mkt_pull_cold': a.get('mkt_pull_cold'), 'cold_n': (r.get('cold_court') or {}).get('n'),
            'mkt_pull_fast': a.get('mkt_pull_fast'), 'fast_n': (r.get('fast_court') or {}).get('n'),
            'cold_since': (r.get('cold_court') or {}).get('changed_at'),
            'tail_margin': a.get('tail_margin', 0.0), 'bias_hl': a.get('bias_hl'), 'wind_regime': a.get('wind_regime'),
            'ladder': ladder, 'chosen_at': r.get('chosen_at')}


def params_of(cfg):
    p = {'skill': bool(cfg.get('skill', True)), 'bias_hl': cfg.get('bias_hl'), 'sd_mult': cfg.get('sd_mult', 1.0),
         'drop_worst': int(cfg.get('drop_worst') or 0), 'wind_regime': bool(cfg.get('wind_regime')),
         'pub_pull': float(cfg.get('pub_pull') or 0.0), 'tail_margin': float(cfg.get('tail_margin') or 0.0),
         'mkt_pull': float(cfg.get('mkt_pull') or 0.0),
         'mkt_pull_pm': (float(cfg['mkt_pull_pm']) if cfg.get('mkt_pull_pm') else None),
         'mkt_pull_bind': float(cfg.get('mkt_pull_bind') or 0.0),
         'mkt_pull_cold': (float(cfg['mkt_pull_cold']) if cfg.get('mkt_pull_cold') else None),
         'mkt_pull_fast': (float(cfg['mkt_pull_fast']) if cfg.get('mkt_pull_fast') else None)}
    p.update({k: v for k, v in (cfg.get('_globals') or {}).items() if k in TUNABLE_GLOBALS})
    return p


def run_market(cfg, ticker_cache=TICKER_CACHE):
    saved = apply_globals(cfg)
    try:
        return _run_market(cfg, ticker_cache)
    finally:
        restore_globals(saved)


def _run_market(cfg, ticker_cache=TICKER_CACHE):
    dry = '--dry' in sys.argv
    _TL.cfg = cfg
    _CALIB[cfg['key']] = measured_calib(cfg) or {}
    now = local_now(cfg)
    print('--- %s (%s) ---' % (cfg['key'], cfg.get('city', '')))
    today = now.date()
    tkey = today.isoformat()
    OUT = os.path.join(HERE, '..', cfg['out'])
    try:
        _h0 = load_log(OUT).get('history') or []
    except Exception:
        _h0 = []
    try:
        _td = load_log(OUT).get('twc_dead') or {}
        if _td.get('at') and not _TWC_DEAD.get('at'):
            _TWC_DEAD.update(_td)
    except Exception:
        pass
    for _leg, _ag, _dis in (('lock', False, None), ('lock-against', True, None), ('lock-disagree', False, True), ('eve', False, None), ('eve-against', True, None), ('fav', False, None)):
        EDGE_GATE[(cfg['key'], _leg)] = edge_court(_h0, _leg.split('-')[0], _ag, _dis)
        _g = EDGE_GATE[(cfg['key'], _leg)]
        print('%s edge court, %s: %s -- %d graded bets, %d won, return %s per $1 (needs %d and at least %s)'
              % (cfg['key'], _leg, 'OPEN' if _g['open'] else 'closed, no bet is named', _g['n'], _g['won'],
                 ('%+.2f' % _g['ret']) if _g['ret'] is not None else '-', EDGE_MIN_N,
                 ('%+.2f' % _g['se']) if _g['se'] is not None else 'its own margin of error'))

    rows = fetch_market(cfg, event_ticker(cfg, today))
    if not rows:
        print('%s: no open market for %s' % (cfg['key'], event_ticker(cfg, today)))
        return 0

    span = RESID_M + BIAS_K + 6
    want = models_for(cfg)
    try:
        fcm = {m: v for m, v in forecast_runs(cfg, span, want).items() if v}
        for m in want:
            if m not in fcm:
                print('model %s returned nothing' % m)
    except Exception as e:
        print('batched forecast failed (%s); falling back to one call per model' % e)
        fcm = {}
        for m in want:
            try:
                fcm[m] = forecast_runs(cfg, span, m)
            except Exception as e2:
                print('model %s unavailable: %s' % (m, e2))
    if not fcm:
        print('no forecast models available')
        return 0
    fc = fcm.get(MODELS[0]) or list(fcm.values())[0]
    # the observation window is deliberately wider than the model window: it also
    # has to score history entries (kept 120 days) and backfill against every
    # settled market Kalshi still lists. At 15 KB the extra span is free.
    daily = daily_series(cfg, today - datetime.timedelta(days=200), today)
    # THE EXCHANGE OUTRANKS THE FEED. Fetched once here and reused for the
    # pending-day scoring below, so this costs no extra call. Everything fitted
    # downstream -- the rolling bias, the peak offset, the residual spread, the
    # backfill -- now takes its actuals from a series that agrees with what
    # actually paid, rather than from whatever IEM has revised since.
    # THREE SOURCES FOR `daily`, APPLIED LEAST AUTHORITATIVE FIRST.
    #
    #   IEM daily          the feed, and it REVISES -- 41/44 against settlement
    #   NWS CLI, final     the settlement instrument itself -- 111/112
    #   expiration_value   what the exchange actually paid -- true by definition
    #
    # Each overwrites the one before it, so a day ends up carrying the best
    # figure available for it: the exchange's own number once it has settled,
    # the climate report before that, the feed only where neither exists.
    #
    # The CLI layer is what fills the gap that used to hurt. A day is FINAL in
    # the climate report at about 2:30 AM but does not settle until 7 or 8 AM,
    # and IEM may never agree with it at all -- New York 2026-09-03 and 09-04
    # both settled 84 while IEM still says 83.0 today. Those days feed the
    # rolling bias, the peak offset and the residual spread, so scoring them
    # against a feed that drifted is a slow leak into every fitted quantity.
    #
    # PRELIMINARIES ARE NOT USED HERE. Their window closes at 4 PM local and New
    # York peaks later often enough to make them wrong 1 day in 3. They are used
    # only as a floor for TODAY, below, where being a lower bound is all that is
    # asked of them.
    _cli = {}
    _portal_today = portal_day(cfg, today)
    _portal_yday = portal_day(cfg, today - datetime.timedelta(days=1))
    if _portal_today or _portal_yday:
        print('%s portal: today %s, yesterday %s' % (cfg['key'],
              _portal_today.get('status'), (_portal_yday.get('status'), _portal_yday.get('max'))))
    try:
        _cli = cli_read(cfg)
    except Exception as e:
        print('%s cli unavailable (%s)' % (cfg['key'], e))

    # THE FIRST NON-PRELIMINARY CLIMATE REPORT, WHICH IS THE TARGET VARIABLE.
    #
    # This model exists to predict what the exchange will PAY, and the rulebook
    # pays on the first official non-preliminary report, explicitly ignoring
    # later revisions. So that -- not the physically-corrected figure -- is the
    # quantity `daily` has to carry. cli_read() keeps the first final for exactly
    # this reason; see the note there on Miami 2026-08-29, where the NWS issued
    # 90 at 4:24 AM and corrected it to 85 forty-six minutes later, and the
    # exchange paid 90.
    #
    # Applied BEFORE settle_corrected, because expiration_value is what actually
    # paid and is therefore the last word on a settled day. This layer's job is
    # the days in between: a day is final in the climate report at ~2:30 AM but
    # does not settle until 7 or 8 AM, and IEM may never agree with either --
    # New York 09-03 and 09-04 both paid 84 while IEM still says 83.0 today.
    # Those days feed the rolling bias, the peak offset and the residual spread.
    #
    # A disagreement bigger than a rounding step is NAMED rather than absorbed.
    # With the first-final rule in place there should be none; if one appears it
    # means either the rule has changed or a report was reissued in a way this
    # does not model, and that is worth seeing rather than smoothing.
    _ncli = 0
    for _k, _v in _cli.items():
        if not _v.get('final') or _v.get('max') is None:
            continue
        _was = daily.get(_k)
        if _was is not None and abs(_was - _v['max']) > 1e-9:
            _ncli += 1
            if abs(_was - _v['max']) > 1.5:
                print('  LARGE climate-report correction %s: %.1f -> %.1f'
                      % (_k, _was, _v['max']))
        daily[_k] = _v['max']
    if _ncli:
        print('%s: %d day(s) set from the first final climate report' % (cfg['key'], _ncli))

    _settled = {}
    try:
        _settled = fetch_settled(cfg)
    except Exception as e:
        print('settled markets unavailable (%s); scoring on the feed alone' % e)
    daily, _nfix = settle_corrected(daily, _settled)
    if _nfix:
        print('%s: %d day(s) corrected to the settlement' % (cfg['key'], _nfix))

    # end one day AHEAD: asos.py treats the end date as the cut-off, so asking
    # for `today` returns almost nothing for today
    ob_last = []
    obh = obs_hourly_range(cfg, today - datetime.timedelta(days=span),
                           today + datetime.timedelta(days=1), sink=ob_last)

    # LIVE METAR OVER THE TOP OF TODAY. IEM stays the archive and the settlement
    # truth; this only fills in hours it has not published yet, and only where
    # the reading is actually higher or missing. A running peak can only go up,
    # so max() is the safe merge -- it can never talk the floor down.
    # THE BOUNDARY, AND IT MATTERS MORE THAN THE FRESHNESS.
    #
    # The rulebook settles on the official daily figure -- CLINYC via The
    # Weather Company -- and IEM's daily max_temp_f is the proxy that has
    # matched it on every settled market checked. That is the truth this record
    # is scored against, and METAR IS NOT IT. An hourly observation is a
    # different measurement: it misses the intra-hour peak, which is the entire
    # reason HOURLY_PEAK_OFFSET exists.
    #
    # So this merge writes obh (the forecast's running floor) and ob_last (the
    # reading shown as "now"). It must never write `daily`. A model that is
    # fresher is worth having; a model scored against a number the exchange does
    # not use is worth nothing, however fresh.
    #
    # The offset stays honest too: it is fitted on PAST days, where obh is still
    # IEM-only, so today's METAR rows cannot drift the calibration.
    _mt = metar_today(cfg, today)
    if _mt:
        _cur = obh.setdefault(tkey, {})
        _new = sorted(h for h in _mt if h not in _cur)
        # IEM PUBLISHES WHOLE DEGREES F, AND max() TREATS ITS ROUNDING AS A
        # HIGHER READING. Both feeds carry the same observation -- the ASOS's
        # Celsius tenth -- but IEM rounds it first, so on 2026-09-08 hour 13
        # IEM's 79.00 beat the METAR's exact 78.98 and the panel printed a
        # settled-looking 79. When the two are within half a degree they ARE
        # the same reading and the unrounded one is the true value; only a
        # genuinely higher IEM figure (a different or later observation) still
        # wins. The running peak can still only rise on new information.
        for _h, _v in _mt.items():
            _old = _cur.get(_h)
            if _old is None or _v > _old or abs(_old - _v) < 0.5:
                _cur[_h] = _v
        # and the reading the panel prints as "now": prefer the newer one
        _lh = max(_mt)
        _iem_h = int(ob_last[0][0][11:13]) if ob_last else -1
        _iem_d = ob_last[0][0][:10] if ob_last else None
        # same rule for the reading printed as "now": the METAR wins its own
        # hour outright, not only when it is an hour IEM has not reached
        if (not ob_last or _iem_d != tkey or _lh > _iem_h
                or (_lh == _iem_h and abs(ob_last[0][1] - _mt[_lh]) < 0.5)):
            ob_last[:] = [('%s %02d:51' % (tkey, _lh), _mt[_lh])]
        print('%s metar: %d hours, %s ahead of IEM%s'
              % (cfg['key'], len(_mt),
                 ('%d' % len(_new)) if _new else 'none',
                 (' (' + ', '.join('%d:00' % h for h in _new) + ')') if _new else ''))

    # AND THE SETTLEMENT FEED'S OWN RUNNING MAX, WHICH OUTRANKS BOTH OF THEM.
    # METAR and IEM measure the station; this is the figure the rulebook names.
    # It is folded into `live` below rather than into obh, because it is a daily
    # maximum and not an hourly observation -- the same shape as daily.py's
    # running figure, and used in exactly the same place.
    _twc = twc_today(cfg, today)
    if _twc.get('max') is not None:
        print('%s twc: max %.0f (history %s, max7 %s), now %s'
              % (cfg['key'], _twc['max'],
                 ('%.0f' % _twc['hist']) if _twc.get('hist') is not None else '-',
                 ('%.0f' % _twc['max7']) if _twc.get('max7') is not None else '-',
                 ('%.0f' % _twc['now']) if _twc.get('now') is not None else '-'))
    else:
        print('%s twc: no reading; floor falls back to the station' % cfg['key'])

    # AND THE STATION'S OWN SIX-HOUR MAXIMUM, which unlike TWC is measured
    # rather than published: 98.1% exact against the exchange's settled figure
    # over 322 market-days, mean error -0.06degF. This one does go in the floor.
    _six = metar_six_max(cfg, today)
    if _six is not None:
        print('%s six-hourly: %.1f degF from the ASOS max groups' % (cfg['key'], _six))
    _dsm = dsm_today(cfg, today)
    if _dsm is not None:
        print('%s daily summary: %.0f at %s (through %s)' % (cfg['key'], _dsm['max'], _dsm['at'],
              'the day' if _dsm['asof'] >= 99 else '%.0f:00' % _dsm['asof']))
    _manh = manh_read(cfg, today, daily)
    if _manh is not None:
        print('%s MANH: %.1f at %s, max %.1f at %s, bias %s over %d days' % (
            cfg['key'], _manh['now'], _manh['at'], _manh['max'], _manh['max_at'], _manh['bias'], _manh['n']))
    _own5 = own5_max(cfg, today)
    if _own5 is not None:
        print('%s own 5-minute feed: %.1f degF since 7 AM at %s' % (cfg['key'], _own5, OWN5[cfg['key']]))
    # the two published forecasts, for the trail (see twc_forecast)
    _twcf = twc_forecast(cfg, today)
    _nwsf = nws_forecast(cfg, today)
    if _twcf is not None or _nwsf is not None:
        print('%s published forecasts: TWC %s, NWS %s' % (
            cfg['key'], ('%.0f' % _twcf) if _twcf is not None else '-',
            ('%.0f' % _nwsf) if _nwsf is not None else '-'))


    bias, nb = rolling_bias(fc, daily, tkey)
    if bias is None:
        print('not enough scored history for a bias (%d days)' % nb)
        return 0
    bias_of = biases_factory(fcm, daily, cfg.get('skill', True), cfg.get('bias_hl'), int(cfg.get('drop_worst') or 0))
    h0_of = lambda k: climate_day_start(
        cfg, datetime.date(*map(int, k.split('-'))))

    # Per-station offset, measured from this market's own history. Assigned to
    # the module globals because the constant is read from every layer of the
    # calculation -- the floor, the residuals, the backfill -- and threading it
    # through all of them would be a large refactor for no behavioural gain.
    # Markets run sequentially, so each sets its own before computing anything.
    global HOURLY_PEAK_OFFSET, OFFSET_SD, SD_MULT
    HOURLY_PEAK_OFFSET, OFFSET_SD = OFFSET_DEFAULT, OFFSET_SD_DEFAULT
    # the market's own spread multiplier (an env override wins, for backlog tests)
    SD_MULT = float(os.environ.get('BV_SD_MULT') or cfg.get('sd_mult', 1.0) or 1.0)
    off_n = 0
    _m = measure_offset(cfg, obh, daily, h0_of)
    if _m:
        HOURLY_PEAK_OFFSET, OFFSET_SD, off_n = _m
        print('%s offset measured: +%.2f degF, sd %.2f, over %d days (defaults %.2f/%.2f)'
              % (cfg['key'], HOURLY_PEAK_OFFSET, OFFSET_SD, off_n,
                 OFFSET_DEFAULT, OFFSET_SD_DEFAULT))
    prior_days = sorted(k for k in fc if k < tkey and k in daily
                        and len(fc[k]) >= 20)[-BIAS_K:]
    biases = bias_of(prior_days)
    if int(biases.get('__drop__') or 0) > 0 and biases.get('__mae__'):
        _rank = sorted(biases['__mae__'], key=biases['__mae__'].get)
        print('%s drops the %d worst runs by %d-day MAE: %s (kept %s)' % (
            cfg['key'], int(biases['__drop__']), DROP_WIN,
            ', '.join('%s %.2f' % (m, biases['__mae__'][m]) for m in _rank[-int(biases['__drop__']):]),
            ', '.join('%s %.2f' % (m, biases['__mae__'][m]) for m in _rank[:-int(biases['__drop__'])])))

    # TODAY'S FLOOR USES THE BEST DATA AVAILABLE, not the same estimate history
    # is stuck with. daily.json carries the station's true running max, which is
    # the settlement source's own figure; the hourly stream plus an offset is
    # only an approximation of it, and approximating when the real number is in
    # hand put 22% on a bracket the day had already passed. History has no
    # choice -- there is no archived running max -- so the residuals keep using
    # the estimate, and the resulting spread is mildly conservative. Take
    # whichever is higher: both are lower bounds on where the day ends up.
    h0 = climate_day_start(cfg, today)
    rmax = running_max(obh, tkey, now.hour, h0)
    est = (rmax + HOURLY_PEAK_OFFSET) if rmax is not None else None
    # THE SETTLEMENT SENSOR'S OWN 5-MINUTE MAXIMUM, plus the measured gap to the
    # true one-minute peak (0.2-0.4 degF), is a better estimate of where the
    # day already stands than the hourly report plus its 0.8 allowance. The
    # hourly stream hides 1.1-1.3 degF on an average day; the 5-minute feed
    # hides a third of that (one-minute archive, 2026-09-06).
    _pk = peak_stats(cfg)
    _gap5 = _pk.get('gap5_mean') if _pk.get('gap5_mean') is not None else 0.3
    _gap5_sd = _pk.get('gap5_sd') if _pk.get('gap5_sd') is not None else 0.45
    _est5 = (_own5 + _gap5) if _own5 is not None else None
    if _est5 is not None and (est is None or _est5 > est):
        est = _est5
    live = iem_today_floor(daily.get(tkey), obh.get(tkey) or {}, h0, rmax)
    # TWC IS SHOWN, NOT TRUSTED. It was briefly folded into this floor and that
    # was a mistake, caught by backtest before it could cost anything.
    #
    # Scored on 315 settled market-days -- all seven cities, 45 days each --
    # against the bracket that actually PAID:
    #
    #     raw IEM daily              310/315   98.4%
    #     TWC obs, calendar day      185/315   58.7%
    #     TWC obs, climate day       185/315   58.7%
    #
    # The two windows score IDENTICALLY, so the midnight-hour question that
    # prompted this is answered and it is not the problem: dropping that hour
    # changes no day in 315. The feed is.
    #
    # Six of the seven cities are never HIGH -- Chicago, Miami, Austin, Denver,
    # Los Angeles and Philadelphia run 0.6 to 1.1 degF LOW with a hard ceiling
    # at 0.0, the exact signature of hourly spot sampling missing an intra-hour
    # peak. That is the same deficiency as the METAR this already reads, so TWC
    # adds nothing there.
    #
    # NEW YORK IS THE OUTLIER, AND IT IS THE MARKET THAT MATTERS MOST HERE:
    # mean +1.18 degF, high on 32 of 45 days, and the tail is not small --
    #
    #     2026-08-10   TWC 91   IEM 85.0   settled "88 or below"
    #     2026-08-03   TWC 84   IEM 80.0   settled 80-81
    #     2026-09-03   TWC 87   IEM 83.0   settled 83-84
    #
    # A floor above the settled bracket does not mis-weight the winning rung, it
    # DELETES it. Fitting each city's own mean bias and subtracting it makes
    # things WORSE, not better -- 147/315, 46.7% -- so the error is not an
    # offset to calibrate away, it is noise with a fat upper tail on the one
    # station we care about most.
    #
    # So the feed carries spurious highs and cannot be a lower bound. What it is
    # good for is TIMING -- on 2026-09-05 it published 79 around 16:25 ET, the
    # market repriced within minutes, and IEM daily did not carry 79 until an
    # hour later. That is worth seeing on the panel, and it is worth nothing in
    # the arithmetic until the spikes can be told from the scoops.
    #
    # THE REAL FAULT THAT DAY WAS IEM DAILY'S LATENCY, not its accuracy.

    # TODAY'S CLIMATE REPORT IS A FLOOR TOO, preliminary or not. Its value is a
    # maximum measured over a window inside the day, so it cannot structurally
    # exceed the day's maximum -- the same argument that makes the six-hourly
    # group safe, and the reason a preliminary that is unfit for SCORING is
    # perfectly fit for BOUNDING. On 2026-09-05 New York's 4:43 PM run already
    # carried 79 at 2:33 PM, three hours before the six-hourly group covering
    # that peak was published at 7:51 PM.
    _ctoday = (_cli.get(tkey) or {}).get('max')
    if _ctoday is not None:
        live = _ctoday if live is None else max(live, _ctoday)
        print('%s climate report today: %.1f%s' % (cfg['key'], _ctoday,
              '' if (_cli.get(tkey) or {}).get('final') else ' (preliminary)'))

    # SO THIS IS THE ONE THAT GOES IN. The six-hourly group is the same class of
    # thing as `live` -- an exact running maximum for the day, not an estimate
    # needing HOURLY_PEAK_OFFSET -- and it is independent of IEM, so it also
    # catches the days IEM has plain wrong. max() because both are lower bounds.
    #
    # Everything downstream reads `live`: the floor, the exactness test that
    # collapses the spread, and snapshot()'s locks. Folding it in here is the
    # whole change, exactly as it was for TWC -- the difference is that this one
    # earned it on 322 days instead of being assumed.
    if _six is not None:
        live = _six if live is None else max(live, _six)
    # the station's daily summary: the same class of figure as the climate report (which is computed from it)
    if _dsm is not None:
        live = _dsm['max'] if live is None else max(live, _dsm['max'])
    # the settlement sensor's own 5-minute maximum: exact, and fresher than
    # the hourly report by up to 55 minutes
    _live_x = live          # the exact bounds alone: the 5-minute feed is whole-degree Celsius
    if _own5 is not None:
        live = _own5 if live is None else max(live, _own5)
    # TWC'S RUNNING MAXIMUM IS NOT A FLOOR, AND CANNOT BE MADE ONE.
    #
    # It used to enter here when an airport's own maximum had reached it. The
    # rulebook forbids both halves of that. GLOBALTEMPERATURE:
    #
    #   "Contract resolution is based on the full precision reported by the
    #    Source Agency. Rounding by media outlets, secondary reporting, or
    #    THIRD-PARTY SUMMARIES does not affect resolution."
    #   "If multiple weather stations exist within <area> ... the designated
    #    'official' or 'primary' station ... shall be used."
    #
    # max7 is a third-party summary -- TWC's spatial analysis over ASOS plus
    # 400,000+ personal stations, which took Midway's figure from a station 20
    # miles away on 2026-09-05. And the corroborating airports are the other
    # stations inside <area> that the second clause excludes by name. Two things
    # the contract disqualifies cannot vouch for each other into a lower bound.
    #
    # What it cost, 2026-09-08: max7 printed 80 at 2:20 PM against a park that
    # peaked at 78.98. The floor took it, the ladder printed 0.000 on "79 or
    # below" -- a rung the market was paying 38c for -- and the panel could not
    # express the disagreement it existed to measure.
    #
    # It stays on the panel as a LEADING INDICATOR, which it has earned: it had
    # New York's 79 on 2026-09-05 two hours before the CLI. Predicting the
    # settlement and bounding it are different jobs. This one only predicts.
    _twcmax = (_twc or {}).get('max') if isinstance(_twc, dict) else None
    _aptmax = apt_max(cfg, today) if OWN5.get(cfg['key']) is None else None
    _twc_corr = (_twcmax is not None and _aptmax is not None and _aptmax >= _twcmax - 1e-9
                 and rmax is not None and _twcmax <= rmax + 2.0 + 1e-9)
    if _twc_corr:
        print('%s TWC running max %.0f corroborated by an airport at %.1f: '
              'reported, NOT counted as a floor' % (cfg['key'], _twcmax, _aptmax))
    cands_fl = [x for x in (est, live) if x is not None]
    obs_far = max(cands_fl) if cands_fl else None
    obs_hr = max(obh.get(tkey) or {0: 0}) if obh.get(tkey) else None
    # WHEN the day's highest reading came, not just through which hour the
    # running maximum was computed: "PEAK · BY 9 AM" read as if the peak had
    # been at 9 when it was the 1 AM reading. The hour of the warmest hourly
    # reading inside the climate day, and the reading itself, so the panel can
    # say "69.1 read at 1 AM" beside the offset-corrected estimate.
    obs_peak_hour, obs_peak_read = None, None
    _day_obs = {h: v for h, v in (obh.get(tkey) or {}).items() if h0 <= h <= now.hour}
    if _day_obs:
        obs_peak_hour = max(_day_obs, key=lambda h: (_day_obs[h], -h))
        obs_peak_read = _day_obs[obs_peak_hour]
    yday = daily.get((today - datetime.timedelta(days=1)).isoformat())
    # the remaining-hours cut-off is the CLOCK hour, matching residuals(), not
    # whichever hour last reported -- otherwise the spread is measured for one
    # horizon and applied to another
    hr0 = now.hour
    rest = [v for h, v in (fc.get(tkey) or {}).items() if h >= hr0]
    fpeak = max(rest) if rest else None
    fadj = point_forecast(fcm, biases, tkey, hr0, yday)
    # WHEN the runs put the peak. At or after 4 PM local it lands after the
    # 1:51 PM six-hour group and the 4 PM preliminary report, so every intraday
    # reading understates the final. The panel says so in the briefing.
    _ph = []
    for _m, _fc in fcm.items():
        _day = _fc.get(tkey) or {}
        _late = [(v, h) for h, v in _day.items() if h >= hr0]
        if _late:
            _ph.append(max(_late)[1])
    peak_hour = int(statistics.median(_ph)) if _ph else None
    # MODEL VERSUS SENSOR, RIGHT NOW. The runs' expected temperature at the
    # latest observed hour against what the station actually read. On
    # 2026-09-06 Las Vegas had a monsoon cell over the airport at 1 PM (78 in
    # rain) while the runs expected the high 80s and the bake held 67% on
    # 86-87; nothing on the sheet said the runs were eight degrees warm. This
    # does not move the forecast (a nudge toward the current reading measured
    # WORSE on New York); it makes the gap visible so the plan can be doubted.
    model_resid = None
    _hobs = {h: v for h, v in (obh.get(tkey) or {}).items() if h0 <= h <= now.hour and v is not None}
    if _hobs:
        _hh = max(_hobs)
        _exp = [x for x in ((fc.get(tkey) or {}).get(_hh) for fc in fcm.values()) if x is not None]
        if _exp:
            _e = statistics.median(_exp)
            model_resid = {'hour': _hh, 'expected': round(_e, 1), 'observed': round(_hobs[_hh], 1),
                           'diff': round(_hobs[_hh] - _e, 1)}

    # TWC'S OWN FORECAST JOINS WHEN THE RECORD SAYS SO (2026-09-07). Its daily
    # maximum has been logged against ours every morning since 09-06; once
    # twenty graded mornings show it beating the consensus by 0.15 F of mean
    # miss in this city, the two are averaged. Measured, per city, from the
    # previous bake's record.published -- never switched on by hand.
    twc_in = False
    try:
        _pub = ((load_log(OUT).get('record') or {}).get('published') or {})
        _po, _pt = (_pub.get('ours') or {}), (_pub.get('twc') or {})
        if fadj is not None and _twcf is not None and (_pt.get('n') or 0) >= 20 \
                and _po.get('mae') is not None and _pt.get('mae') is not None and _pt['mae'] <= _po['mae'] - 0.15:
            fadj = round(0.5 * fadj + 0.5 * float(_twcf), 2)
            twc_in = True
            print('%s TWC forecast joins the consensus (%.2f vs ours %.2f over %d mornings)' % (cfg['key'], _pt['mae'], _po['mae'], _pt['n']))
    except Exception as e:
        print('twc roster check skipped (%s)' % e)
    try:
        fresh_peaks = fresh_runs(cfg, hr0)
    except Exception as e:
        fresh_peaks = None
        print('fresh runs unavailable: %s' % e)

    # THE PUBLIC-FORECAST PULL on the live call (see PUB_PULL_T); snapshot() applies the same to every lock.
    # NWS as published this morning (the 7-9 AM trail row of this day in the last bake), else the forecast now.
    _fadj0, _pull_lift_live = fadj, 0.0        # the consensus before either pull, for the sheet's centre line
    _pull_nws = None
    try:
        for _h in (load_log(OUT).get('history') or []):
            if _h.get('date') == tkey:
                _pull_nws = next((float(t['nws_fc']) for t in (_h.get('trail') or [])
                                  if 7 <= (t.get('h') or -1) <= 9 and t.get('nws_fc') is not None), None)
    except Exception as e:
        print('pull: morning NWS unread (%s)' % e)
    if _pull_nws is None and _nwsf is not None:
        _pull_nws = float(_nwsf)
    _pull_nbm = (fresh_peaks or {}).get('ncep_nbm_conus')
    _pull_on = cfg['key'].endswith('_high') and '--backfill' not in sys.argv
    if _pull_on and fadj is not None:
        _l = pub_pull_lift(cfg.get('pub_pull'), fadj, _pull_nws, _pull_nbm)
        if _l:
            print('%s public-forecast pull: +%.2f (ours %.2f, NWS %s, NBM %s, w %s)' % (cfg['key'], _l, fadj, _pull_nws, _pull_nbm, cfg.get('pub_pull')))
            fadj = round(fadj + _l, 2)
            _pull_lift_live = round(_l, 2)
    cands = [x for x in (obs_far, fadj) if x is not None]
    if not cands:
        print('no forecast and no observations yet')
        return 0
    # NO LIVE RUN, NO CALL (2026-11-17). Today's hours come only from the live run (the archive ends yesterday), so
    # when it times out no model has today and the call above was the floor alone: 01:20 ET on 11-17 put 100% on
    # "54 or below" off a 44.8 overnight reading, the market at 63% on 57-58. Keep the last bake instead.
    if not any(f.get(tkey) for f in fcm.values()):
        # A REPLAY STILL SCORES THE PAST (2026-11-22). The tuner's replay (rescore.replay, --backfill) grades only settled
        # days, which come from the archive, not today's live run. On 11-21 one 429 on today's forecast made this branch
        # return before the replay file was written, the tuner logged "incumbent replay failed", and NY high went a day
        # untuned. A live bake still keeps the last one; a replay writes its history without today.
        if '--backfill' in sys.argv and not dry:
            _res = residuals(fcm, bias_of, daily, obh, LOCK_HOUR, tkey, h0_of)
            _sdl, _ = spread(_res, LOCK_HOUR, False)
            _hist = {h['date']: h for h in load_log(OUT).get('history', [])}
            for h in backfill(fcm, bias_of, daily, obh, (_settled or fetch_settled(cfg)), _sdl,
                              cfg=cfg, h0_of=h0_of, res=_res):
                _hist.setdefault(h['date'], h)
            with open(OUT, 'w') as f:
                json.dump({'history': sorted(_hist.values(), key=lambda h: h['date'], reverse=True)[:120]}, f, separators=(',', ':'))
            print('%s: no forecast hour for today -- replay wrote %d past day(s) without today' % (cfg['key'], len(_hist)))
            return 0
        print('%s: no forecast hour for today (live run unavailable) -- not writing, the last bake stands' % cfg['key'])
        return 0
    pred = max(cands)
    if not (-40.0 < pred < 130.0):
        print('%s: implausible prediction %.1f -- refusing to write' % (cfg['key'], pred))
        return 0
    res = residuals(fcm, bias_of, daily, obh, now.hour, tkey, h0_of)
    # same rule as snapshot(): no forecast hour left in the day is the strongest
    # binding case, and `obs_far >= fadj` failed against a None fadj -- so a
    # finished day kept a full forecast spread. Distinguish "the day is over"
    # from "the forecast never arrived", which must not collapse anything.
    over_now = bool(fc.get(tkey)) and not [h for h in (fc.get(tkey) or {}) if h >= hr0]
    binding_now = (obs_far is not None
                   and ((fadj is not None and obs_far >= fadj) or over_now))
    # THE MARKET PULL on the live call (see market_centre); snapshot() applies the same to every lock
    _mk_centre = market_centre(rows) if _pull_on else None
    _mw_live = mkt_bind_w(cfg, now.hour, over_now) if binding_now else mkt_w(cfg, now.hour, now.month, climb_of(obh.get(tkey), now.hour))   # a binding hour has its own weight, 0 until its court rules
    _mp_live = mkt_pull_shift(_mw_live, pred, _mk_centre, obs_far) if _pull_on else 0.0
    if abs(_mp_live) > 0.005:
        print('%s market pull: %+.2f (ours %.2f, market centre %.2f, w %s%s)' % (cfg['key'], _mp_live, pred, _mk_centre, _mw_live, ', binding' if binding_now else ''))
        pred = round(pred + _mp_live, 2)
    # the centre, in parts, for the sheet (user 2026-11-01: explain the number now that two pulls move it)
    _centre = {'models': (round(_fadj0, 2) if _fadj0 is not None else None), 'pull': _pull_lift_live,
               'pull_ref': ({'nws': _pull_nws, 'nbm': _pull_nbm} if _pull_lift_live else None),
               'mkt': round(_mp_live, 2), 'mkt_centre': (round(_mk_centre, 2) if _mk_centre is not None else None),
               'floor': (round(obs_far, 2) if obs_far is not None else None), 'binding': bool(binding_now),
               'pred': round(pred, 2)}
    sd, nsd = spread(res, now.hour, binding_now)
    if binding_now:
        exact_now = (live is not None and obs_far <= live + 1e-9)
        sd = min(sd, max(EXACT_FLOOR_SD_MIN,
                         math.sqrt(max(sd * sd - OFFSET_SD * OFFSET_SD, 0.0)))
                     if exact_now else OFFSET_SD)
        if _est5 is not None and _est5 >= (rmax + HOURLY_PEAK_OFFSET if rmax is not None else -99):
            # the floor came from the 5-minute feed: what is hidden is the
            # 5-minute gap, not the hourly one
            sd = min(sd, max(EXACT_FLOOR_SD_MIN, _gap5_sd))
    # PEAK BEHIND US: how likely the day's high has already happened at this
    # hour, from the one-minute archive, conditioned on cooling when the
    # latest reading sits a degree under the running max. Reported for the
    # sheet; and when it is near-certain AND the 5-minute feed is in hand, the
    # remaining spread is the 5-minute gap even if the runs still hope for more.
    peak_done = None
    _bhs = _pk.get('by_hour') or {}
    # the archive table runs 10:00-21:00; past its last hour the day is only
    # more decided, so the last row stands in (New York at 10 PM had no row,
    # so no peak-behind-us figure and no day-decided collapse)
    _bh = _bhs.get(str(now.hour)) or (_bhs.get(str(max(int(h) for h in _bhs))) if _bhs and now.hour > max(int(h) for h in _bhs) else None)
    if _bh:
        _lastv = None
        _hobs2 = {h: v for h, v in (obh.get(tkey) or {}).items() if h0 <= h <= now.hour and v is not None}
        if _hobs2:
            _lastv = _hobs2[max(_hobs2)]
        _o5 = own5_row(cfg, today) if _own5 is not None else None
        # the 5-minute reading is the fresher one only WHEN IT IS: the worker's log for Las Vegas stopped at 4:40 PM
        # on 09-30, and its 'last' (93.2, the day's peak) kept the day "not cooling" all evening while the hourly
        # reports fell to 85 -- so the day was never decided and the sheet held 94-95 against a settled 92-93.
        _o5h = None
        try:
            _o5h = int(str((_o5 or {}).get('at') or '').split(':')[0])
        except ValueError:
            pass
        if _o5 and isinstance(_o5.get('last'), (int, float)) and (not _hobs2 or (_o5h is not None and _o5h >= max(_hobs2))):
            _lastv = _o5['last']
        _runmax = max(x for x in (rmax, _own5) if x is not None) if (rmax is not None or _own5 is not None) else None
        cooling = (_lastv is not None and _runmax is not None and _lastv <= _runmax - 1.0)
        pd = _bh.get('p_done_cooling') if (cooling and _bh.get('p_done_cooling') is not None and (_bh.get('n_cooling') or 0) >= 8) else _bh.get('p_done')
        peak_done = {'p': pd, 'cooling': cooling, 'hour': now.hour, 'n': _pk.get('n_days'),
                     'last': _lastv, 'run_max': _runmax}
        if pd is not None and pd >= 0.85 and _est5 is not None and not binding_now:
            sd = min(sd, max(EXACT_FLOOR_SD_MIN, _gap5_sd + 0.15))
            print('%s peak behind us %.0f%% at %d:00 with the 5-minute feed in hand: spread %.2f' % (cfg['key'], 100 * pd, now.hour, sd))
    # THE DAY IS DECIDED. The six-hour group is the ASOS's own maximum over
    # its window -- exact, not sampled -- so once the group that carried the
    # day's high has landed, every hourly reading since has stayed a degree
    # under it, and the one-minute archive puts the peak behind us, what is
    # left is the rounding of that exact figure. New York 2026-09-06 at
    # 10 PM: the 2-8 PM group read 75.9, the station 66 and falling, and the
    # sheet still said 79% on 75-76 with a fifth of the mass above 76.5, the
    # hidden-peak spread applied to a peak that was no longer hidden.
    day_decided = False
    _sw = SIX_WINDOW.get(cfg['key'])
    if _six is not None and _sw and now.hour >= _sw[1] and peak_done and peak_done.get('cooling') \
            and (peak_done.get('p') or 0) >= 0.95:
        # the :51 report keyed at the window's end hour is the first one AFTER the group (h > end skipped it)
        _after = [v for h, v in (obh.get(tkey) or {}).items() if h >= _sw[1] and v is not None]
        _since_ok = all(v <= _six - 0.5 for v in _after)
        _hourly_ok = (rmax is None or rmax <= _six + 0.5)
        if _since_ok and _hourly_ok:
            day_decided = True
            # the exact figure: the group, or the settlement sensor's own 5-minute
            # maximum where that runs higher (the group is whole-degree Celsius)
            # A FLOOR IS A LOWER BOUND AND MUST NEVER FALL. This line used to
            # read max(_six, _own5), which DISCARDED the climate report and
            # every other bound already established, and it did it while
            # collapsing the spread to 0.15 -- so a stale figure became a
            # near-certainty. 2026-09-08 at 6:05 PM: CLINYC read 80 (peak
            # 2:26 PM), the 8 AM-1:51 PM group read 78.98 because the peak fell
            # in the NEXT group, which had not been published yet, and the
            # panel printed 100% on "79 or below" against a market at 0.5%.
            # Confidently wrong, in the direction of the open position.
            # `live` carries the exact bounds and `_ctoday` the settlement
            # source; including both makes this monotone by construction.
            # THE 5-MINUTE MAXIMUM IS NOT ONE OF THEM (2026-09-30). It is whole-degree Celsius: 37 C reads
            # 98.6 F under a group that measured 98.06, and max() took it -- 99-100 at 75% from 7 PM on
            # Austin 09-20, -25, -28 and -30 (and Las Vegas 09-07), every one settled a bracket lower with
            # the market at 99.5%. It moves the figure only a whole degree past it, as in decided_by_exact.
            _exact = own5_past(max(x for x in (_six, _ctoday, _live_x) if x is not None), _own5)
            pred, obs_far, sd = _exact, _exact, 0.15
            print('%s day decided: the %d-%d group read %.1f, readings since a degree under, peak behind us %.0f%% -- spread %.2f'
                  % (cfg['key'], _sw[0], _sw[1], _six, 100 * (peak_done.get('p') or 0), sd))
    # DECIDED BY AN EXACT FIGURE, BEFORE THE AFTERNOON'S SIX-HOUR GROUP LANDS (2026-09-27).
    # The rule above waits for the group that carried the high, which in New York is published at 7:51 PM.
    # Until then the floor is max(estimate, exact), where the estimate is the hourly maximum plus the
    # mean gap to the true peak (+0.75) -- and the comment that introduced it calls both "lower bounds".
    # The estimate is not one: it is a mean, and on a day whose hourly maximum IS the day's maximum it
    # overshoots by the whole offset. With 98 on the hourly stream the floor read 98.75, the pick moved
    # up a bracket to 99-100, and it stayed there with the climate report printed at 98 and the market
    # at 98% on 97-98 (Austin 09-25; the same shape on Austin 09-16, -19, -20 and Las Vegas 09-12, -19,
    # -22). Measured on the trail, 60 city-days 09-07..09-26: the pick was right on 80% of days at 6 PM,
    # 87% at 7 and 88% at 8, with the market at 100%. This rule (decided_by_exact, replayed on those
    # rows) makes that 83 / 95 / 95%: it changed 14 hourly picks, all 14 to the bracket that settled.
    # A looser form, without the archive's peak-behind-us test, reached 100% from 7 PM; not adopted.
    # So: an exact figure in hand (today's climate report, a six-hour group, the station's daily
    # figure), the hourly stream no higher than it, the air 2 F under it, the one-minute archive putting
    # the peak behind us -- then the figure stands in place of the estimate. The 5-minute feed is in
    # whole degrees Celsius on most reports (98.6 is 37 C, anything from 97.7 to 99.5 F), so it moves
    # the figure only when it sits a whole degree past it.
    if not day_decided:
        # ...AND ONLY AS FAR AS THE FIGURE REACHES (2026-09-30). New York's 4 PM report said 73; the 4:51 PM
        # reading was 73.04, the sheet rightly moved to 74-75, and at 5:55 PM this rule took the report's 73
        # back as the day's figure -- 72-73 at 100%, the 6 PM final, against a 74 settlement and a market
        # already at 99.5%. A figure is exact through its own as-of time and says nothing about a reading
        # taken after it: each travels with that time, and one hourly report after it within a degree
        # leaves the estimate standing.
        _crow = _cli.get(tkey) or {}
        _casof = 99.0 if _crow.get('final') else _crow.get('asof')
        _ex = decided_by_exact(now.hour, peak_done,
                               ((_ctoday, _casof), (_six, SIX_THROUGH.get(cfg['key'])),
                                (_dsm['max'] if _dsm else None, _dsm['asof'] if _dsm else None), (iem_today_floor(daily.get(tkey), obh.get(tkey) or {}, h0, rmax), None)),
                               rmax, _own5, {h: v for h, v in (obh.get(tkey) or {}).items() if h0 <= h <= now.hour})
        if _ex is not None:
            day_decided = True
            pred, obs_far, sd = _ex, _ex, 0.15
            print('%s day decided by the exact figure %.1f (climate report %s, six-hour %s): the air at %.1f, '
                  'peak behind us %.0f%% -- the hourly estimate %.2f is set aside'
                  % (cfg['key'], _ex, _ctoday, _six, peak_done['last'], 100 * (peak_done.get('p') or 0),
                     (rmax + HOURLY_PEAK_OFFSET) if rmax is not None else float('nan')))
    # THE BOUNDARY STRADDLE (see boundary_straddle): until today's climate report is in hand, a front that crossed the
    # climate day's first minute keeps the day open between the two readings, whatever the exact-figure rules decided
    # from the hours after it (the six-hour groups start at 2 AM and cannot see 1:00-1:51).
    try:
        _bs = boundary_straddle(cfg, today, obh, tkey, h0, rmax) if cfg['key'].endswith('high') else None
    except Exception as e:
        _bs = None; print('straddle check failed (%s)' % e)
    if _bs is not None and _ctoday is None and _dsm is None:
        day_decided = False
        pred = max(pred, _bs['est']); sd = max(sd, _bs['sd'])
        print('%s straddle holds the day open: centre %.1f, spread %.2f' % (cfg['key'], pred, sd))
    res_lock = residuals(fcm, bias_of, daily, obh, LOCK_HOUR, tkey, h0_of)
    sd_lock, _ = spread(res_lock, LOCK_HOUR, binding_now)


    # THE CUT IS WHAT WAS MEASURED, NOT WHAT WAS ESTIMATED (2026-09-30). The ladder deletes every outcome under
    # its floor, and that floor was max(hourly max + the mean gap to the true peak, 5-minute max + its gap, exact
    # figures). The two estimates are MEANS: on a day whose hourly reading IS the peak they overshoot, and the
    # cut then deleted the bracket that settles. Las Vegas 09-30: 93.02 read at 4:56 PM, the estimate 93.81, the
    # cut at 93.31 -- 94-95 at 87% against a market at 99.5% on 92-93. The estimates still set the CENTRE (pred);
    # the cut is the exact bounds, the warmest hourly reading itself, and the 5-minute maximum less its Celsius
    # rounding (0.9 F). Trail replay 09-07..30, 6,082 open-day rows in three cities: log loss .910 -> .813
    # (Las Vegas .862 -> .649), better in every city both binding and open; top pick 3,905 -> 3,912.
    _cut_c = [x for x in (_live_x, rmax, (_own5 - 0.9) if _own5 is not None else None) if x is not None]
    cut_far = obs_far if (day_decided or not _cut_c) else max(_cut_c)
    ps = ladder_probs(cfg, rows, pred, sd, cut_far, res, binding_now)
    # THE AFTERNOON BLEND (2026-09-13). After 1 PM the ladder was still a
    # symmetric forecast around a number; the afternoon table (afternoon.json)
    # says, for this city, season and hour, how the official max actually ends
    # up relative to the running hourly max. Its weight is measured on the real
    # ladders by price_study.afternoon_blend and is zero until that court has
    # ruled; a decided day keeps its collapsed spread untouched.
    emp_w = 0.0
    _climb_now = climb_now(cfg, _day_obs, now)
    # A binding afternoon blends too, at its own measured weight (2026-10-22): the
    # floor is where the day stands, not where it ends -- 10-22 read 64 at 1:51 PM,
    # still rising, and settled 67 while the collapsed spread gave 67-68 0.6%.
    if _climb_now and _climb_now.get('p1') is not None and not day_decided and now.hour >= 13:
        emp_w = measured_emp_w(cfg, now.hour, binding=binding_now)
        if emp_w > 0:
            _R = int(round(_climb_now['run']))
            _p0, _p1, _p2 = _climb_now['p0'], _climb_now['p1'], _climb_now['p2']
            _p3 = _climb_now.get('p3') or 0.0
            _mass = {_R: _p0, _R + 1: max(0.0, _p1 - _p2), _R + 2: max(0.0, _p2 - _p3),
                     _R + 3: 0.6 * _p3, _R + 4: 0.3 * _p3, _R + 5: 0.1 * _p3}
            _emp = [sum(v for t, v in _mass.items()
                        if (r['lo'] is None or t >= r['lo']) and (r['hi'] is None or t <= r['hi']))
                    for r in rows]
            _et = sum(_emp) or 1.0
            ps = [emp_w * e / _et + (1.0 - emp_w) * p for e, p in zip(_emp, ps)]
            _st = sum(ps) or 1.0
            ps = [p / _st for p in ps]
            print('%s afternoon blend: %.0f%% on the climb table (%s %dh, n=%d)'
                  % (cfg['key'], 100 * emp_w, _climb_now.get('season'), _climb_now.get('h'), _climb_now.get('n') or 0))
    best = max(range(len(rows)), key=lambda i: ps[i])
    mbest = max(range(len(rows)), key=lambda i: rows[i]['mid'])

    # ---- TOMORROW: the plan, not the call -----------------------------------
    # Kalshi opens the next day's ladder in the afternoon, so most evenings there
    # is already a market to look at. Worth showing because the ladder is placed
    # off a model forecast and inherits its warm bias, which is exactly where a
    # disagreement worth acting on tends to sit.
    tom = None
    try:
        tdate = today + datetime.timedelta(days=1)
        tkey2 = tdate.isoformat()
        trows = fetch_market(cfg, event_ticker(cfg, tdate))
        tp = point_forecast(fcm, biases, tkey2, 0, daily.get(tkey) or obs_far)
        # THE PREP, WHETHER OR NOT THE LADDER EXISTS. Before ~10 AM there is no
        # market for tomorrow and the column stood empty. What a reader can
        # prepare against without a ladder: our number, each run's own peak,
        # the two official forecasts, and when the peak comes.
        t_models, t_ph = {}, []
        t_sd, t_court = TOMORROW_SD, None
        court = dayahead_court(cfg)
        if court:
            # THE CITY'S OWN DAY-AHEAD COURT: each run's raw peak plus that
            # model's measured day-ahead bias, an equal mean of the five real
            # models (HRRR is the GFS again at this range), and the spread the
            # court measured. No swing damping here: the residuals were taken
            # on the undamped mean, so they already hold whatever the models
            # overdo.
            for _m, _fc in fcm.items():
                _day = _fc.get(tkey2) or {}
                if len(_day) >= 20 and _m in court['bias']:
                    _pk = max(_day.items(), key=lambda kv: kv[1])
                    t_models[_m] = round(_pk[1] + court['bias'][_m], 1)
                    t_ph.append(_pk[0])
            if t_models:
                tp = statistics.mean(t_models.values())
                t_sd = court.get('sd') or TOMORROW_SD
                t_court = {'n': court.get('n'), 'sd': court.get('sd'), 'mae': court.get('mae'),
                           'p_within1': court.get('p_within1'), 'from': court.get('from'), 'to': court.get('to'),
                           'kernel': DAYAHEAD_KERNEL}
                # THE SPREAD BIN (idea 2, 2026-09-13): when the study ruled that
                # same-bin residuals price better than the pooled list, and the
                # bin has its minimum, tomorrow's ladder is priced from the
                # residuals of days whose runs disagreed like today's do.
                _spr = max(t_models.values()) - min(t_models.values())
                t_court['spread'] = round(_spr, 2)
                if court.get('spread_use') and court.get('spread') and len(court['spread']) == len(court['resid']):
                    _split = float(court.get('spread_split') or 5.0)
                    _hi = _spr >= _split
                    _bin = [r for r, sp in zip(court['resid'], court['spread']) if (sp >= _split) == _hi]
                    if len(_bin) >= int(court.get('spread_min') or 40):
                        court = dict(court, resid=_bin)
                        t_court['spread_bin'] = ('>=%g' % _split) if _hi else ('<%g' % _split)
                        t_court['spread_bin_n'] = len(_bin)
        if not t_models:
            for _m, _fc in fcm.items():
                _day = _fc.get(tkey2) or {}
                if len(_day) >= 20 and biases.get(_m) is not None:
                    _pk = max(_day.items(), key=lambda kv: kv[1])
                    t_models[_m] = round(_pk[1] - biases[_m], 1)
                    t_ph.append(_pk[0])
        t_prep = {'pred': round(tp, 2) if tp is not None else None, 'sd': t_sd, 'court': t_court,
                  'models': t_models,
                  'peak_hour': int(statistics.median(t_ph)) if t_ph else None,
                  'twc_fc': twc_forecast(cfg, tdate), 'nws_fc': nws_forecast(cfg, tdate)}
        if trows and tp is not None and -40.0 < tp < 130.0:
            tps = dayahead_distribution(trows, tp, court) if t_court else distribution(trows, tp, TOMORROW_SD, None)
            tb = max(range(len(trows)), key=lambda i: tps[i])
            tm = max(range(len(trows)), key=lambda i: trows[i]['mid'])
            tom = {
                'date': tkey2, 'event': event_ticker(cfg, tdate),
                'state': market_state(cfg, trows, now),
                'pred': round(tp, 2), 'sd': t_sd, 'court': t_court,
                'pick': trows[tb]['label'], 'p': round(tps[tb], 4),
                'market_pick': trows[tm]['label'], 'market_p': trows[tm]['mid'],
                'agree': tb == tm,
                'ladder': [{'label': r['label'], 'lo': r['lo'], 'hi': r['hi'],
                            'ticker': r.get('ticker'),
                            'ours': round(pp, 4), 'market': r['mid'],
                            'bid': r['bid'], 'ask': r['ask'],
                            'nbid': r['nbid'], 'nask': r['nask'],
                            'ysize': r['ysize'], 'nsize': r['nsize'],
                            'vol': r['vol']}
                           for r, pp in zip(trows, tps)],
                'link': (cfg['url'] + '/' + event_ticker(cfg, tdate).lower())
                        if cfg.get('url') else None,
                # the bet and the book the panel used to compute for itself, so
                # the overnight plan is written down and can be graded
                'bet': best_bet(trows, tps, 'eve'),
                'book': lock_book(trows, tps, 'eve'),
                'shadow': withheld(trows, tps, 'eve'),
                'picks_agree': picks_agree(trows, tps),
                'edge_gate': EDGE_GATE.get((cfg['key'], 'eve')),
            }
            tom.update({k: v for k, v in t_prep.items() if k not in ('pred', 'sd')})
        elif not trows:
            tom = {'date': tkey2, 'event': event_ticker(cfg, tdate),
                   'state': market_state(cfg, [], now), 'ladder': []}
            tom.update(t_prep)
    except Exception as e:
        print('tomorrow unavailable: %s' % e)

    log = load_log(OUT)
    hist = {h['date']: h for h in log.get('history', [])}

    # THE OVERNIGHT PLAN, LOGGED (2026-09-07). Tomorrow's bet was arithmetic in
    # the panel and never written down, so nothing could say whether the
    # evening draft pays or how often the morning reverses it. The first bake
    # at or after EVE_HOUR local writes it once into tomorrow's entry; the
    # day's scoring grades it beside the noon lock (eve_result, eve_hit).
    if tom and (tom.get('bet') or tom.get('shadow')) and now.hour >= EVE_HOUR:
        e2 = hist.get(tom['date']) or {'date': tom['date'], 'event': tom['event']}
        if 'eve' not in e2:
            e2['eve'] = {'at': now.strftime('%H:%M'), 'pred': tom.get('pred'), 'sd': tom.get('sd'),
                         'pick': tom.get('pick'), 'p': tom.get('p'),
                         'market_pick': tom.get('market_pick'), 'market_p': tom.get('market_p'),
                         'bet': tom.get('bet'), 'book': tom.get('book'), 'shadow': tom.get('shadow'),
                         # the ladder with the market's own odds, so the centre blend can be judged on this leg
                         # once enough evenings are in (none was stored before 2026-11-01)
                         'ladder': [{'label': r['label'], 'lo': r['lo'], 'hi': r['hi'], 'ours': r.get('ours'), 'market': r.get('market')}
                                    for r in (tom.get('ladder') or [])]}
            hist[tom['date']] = e2
            _b = tom.get('bet') or tom['shadow']
            print('%s overnight plan logged for %s: %s%s %s at %.2f' % (
                cfg['key'], tom['date'], '' if tom.get('bet') else '(not named, the edge court is closed) ',
                _b['dir'], _b['label'], _b['price']))

    if '--backfill' in sys.argv:
        added = 0
        for h in backfill(fcm, bias_of, daily, obh, (_settled or fetch_settled(cfg)), sd_lock,
                          cfg=cfg, h0_of=h0_of, res=res_lock):
            if h['date'] not in hist:
                hist[h['date']] = h
                added += 1
        print('backfilled %d day(s)' % added)

    # ---- lock one decision per day, at or after noon ET, never overwritten
    entry = hist.get(tkey)
    if entry is None:
        entry = {'date': tkey, 'event': event_ticker(cfg, today)}
        hist[tkey] = entry
    _pull_at = {}
    _mpull_at = {}

    def snapshot(hour):
        """Our call AS OF `hour` today, however late the job actually runs.

        Cron slots get delayed or skipped, and a noon lock computed from 2pm
        data would quietly be hindsight rather than a forecast. So the lock is
        rebuilt for its own hour: the forecast uses only hours from then on,
        and the floor is the running max through then, taken from the hourly
        stream (+ offset) rather than today's live daily max.
        """
        # THE STRADDLE BINDS THE LOCK TOO (2026-10-17). Rebuilt from scratch for its hour, the lock never saw the 1 AM
        # boundary: on 10-17 the live call said 62-63 at 92% while the noon lock was written "61 or below, 100%". Until the
        # climate report is in, a lock on a front day is the boundary estimate -- unless the forecast for the rest of the
        # day comes within a degree of it, when the spread widens to let the afternoon win.
        if _bs is not None and _ctoday is None and _dsm is None:
            pf_s = point_forecast(fcm, biases, tkey, hour, yday)
            pr_s = max(_bs['est'], pf_s if pf_s is not None else -999.0)
            sd_s = _bs['sd'] if (pf_s is None or pf_s < _bs['est'] - 1.0) else max(_bs['sd'], 1.2)
            return (pr_s, sd_s, ladder_probs(cfg, rows, pr_s, sd_s, rmax,
                                             residuals(fcm, bias_of, daily, obh, hour, tkey, h0_of), False), rmax)
        # a day already decided (see "day decided") is decided for every lock made from now on as well
        if day_decided and hour >= now.hour:
            return (pred, sd, ladder_probs(cfg, rows, pred, sd, obs_far,
                                           residuals(fcm, bias_of, daily, obh, hour, tkey, h0_of), True), obs_far)
        r = running_max(obh, tkey, min(hour, now.hour), h0)
        fl = (r + HOURLY_PEAK_OFFSET) if r is not None else None
        # For an hour already past, the hourly stream only ESTIMATES the running
        # max (it misses the intra-hour peak). But if the hourly series already
        # peaked at or before this hour, the day's true max had been reached by
        # then, so the exact figure applies rather than the estimate. That is
        # not hindsight -- it uses only WHEN the observed peak happened. Without
        # it a 6pm call on a day that peaked at 3pm was built on 83.62 when 84.0
        # was known, landing the estimate a tenth of a degree off a bracket edge.
        oh = obh.get(tkey) or {}
        peak_h = max(oh, key=lambda k: oh[k]) if oh else None
        if live is not None and ((hour >= now.hour)
                                 or (peak_h is not None and peak_h <= hour)):
            fl = live if fl is None else max(fl, live)
        pf = point_forecast(fcm, biases, tkey, hour, yday)
        # the public-forecast pull (see PUB_PULL_T): this morning's NWS from the trail, NBM's day-ahead peak
        _pn, _pb = _pull_nws, _pull_nbm
        _lift = pub_pull_lift(cfg.get('pub_pull'), pf, _pn, _pb) if _pull_on else 0.0
        _pr0 = max([x for x in (fl, pf) if x is not None] or [None])
        if _lift:
            pf += _lift
        cand = [x for x in (fl, pf) if x is not None]
        if not cand:
            return None
        pr = max(cand)
        _pull_at[hour] = {'w': float(cfg.get('pub_pull') or 0.0), 'nws': _pn, 'nbm': _pb, 'lift': round(pr - _pr0, 2) if _pr0 is not None else 0.0}
        # NO REMAINING HOURS IS THE STRONGEST BINDING CASE, NOT A MISSING ONE.
        # point_forecast returns None once no forecast hour is left in the day,
        # and `fl >= pf` then failed against None -- so the most finished day
        # possible was treated as wide open. Distinguish that from a forecast
        # that never arrived, which must NOT collapse the spread.
        day_has_fc = bool(fc.get(tkey))
        hours_left = len([h for h in (fc.get(tkey) or {}) if h >= hour])
        over = day_has_fc and hours_left == 0
        bind = (fl is not None and ((pf is not None and fl >= pf) or over))
        # the market pull (see market_centre): the lock's centre moves toward the market's, never on a binding hour;
        # the court in tune.py replays other weights from pred - shift
        _c3 = climb_of(oh, min(hour, now.hour))
        _mw = mkt_bind_w(cfg, hour, over) if bind else mkt_w(cfg, hour, int(tkey[5:7]), _c3)   # binding: its own weight (mkt_pull_bind), 0 until the binding court rules
        _ms = mkt_pull_shift(_mw, pr, _mk_centre, fl) if _pull_on else 0.0
        if abs(_ms) > 0.005:
            pr = round(pr + _ms, 2)
        _mpull_at[hour] = {'w': _mw, 'mk': (round(_mk_centre, 2) if _mk_centre is not None else None), 'shift': round(_ms, 2)}
        if _c3 is not None:
            _mpull_at[hour]['c3'] = round(_c3, 1)   # the climb over the three hours before: the fast court's rows
        if bind:
            _mpull_at[hour]['b'] = 1   # the lock was binding: the binding court's rows
        _res_h = residuals(fcm, bias_of, daily, obh, hour, tkey, h0_of)
        sdh, _ = spread(_res_h, hour, bind)
        # ONCE THE FLOOR BINDS, THE DAY IS OVER.  `bind` means no remaining hour
        # is forecast above what the station has already recorded, so the high is
        # not going to move: the only live question is whether the true peak sat
        # a little above the samples we have. That is the offset's uncertainty,
        # nothing like a forecast's.
        #
        # This used to apply only when daily.json had published an exact figure,
        # and daily.json lags. On a day where it had not, the full forecast
        # spread survived to midnight -- Denver 2026-09-04 closed at 92.7 with
        # the market at 99.5% on 92-93, and this model still put 23% on 94-95
        # and called buying it at 1c a 21c edge. It was betting on a day that had
        # already happened.
        if bind and fl is not None:
            exact = (live is not None and fl <= live + 1e-9)
            sdh = min(sdh, max(EXACT_FLOOR_SD_MIN,
                               math.sqrt(max(sdh * sdh - OFFSET_SD * OFFSET_SD, 0.0)))
                           if exact else OFFSET_SD)
        # the cut is the reading itself, not reading + offset (see "THE CUT IS WHAT WAS MEASURED")
        cut_h = r
        if live is not None and ((hour >= now.hour) or (peak_h is not None and peak_h <= hour)):
            cut_h = live if cut_h is None else max(cut_h, live)
        return pr, sdh, ladder_probs(cfg, rows, pr, sdh, cut_h if cut_h is not None else fl, _res_h, bind), fl

    def make_lock(hour):
        _TL.tail_last = None
        snap = snapshot(hour)
        if snap is None:
            return None
        _tail = getattr(_TL, 'tail_last', None)
        pred, sd, ps, fl = snap
        best = max(range(len(rows)), key=lambda i: ps[i])
        # THE CONTROL (2026-11-18, user: "take a step back and recognize if youre actually making improvements"). The
        # pulls added on 11-18 (binding, cold-season, fast-morning) were each ruled on 8-26 locks that had already been
        # looked at many ways -- they cannot prove themselves on those days. So every lock from now on also carries
        # what the 11-17 settings would have said, BASE_OFF applied and nothing else changed, and report.py can grade
        # the two side by side on days neither has seen. Remove a key from BASE_OFF only when its change is retired.
        _base = None
        _kp = {k: cfg.get(k) for k in BASE_OFF}
        _sv = (dict(_pull_at), dict(_mpull_at), getattr(_TL, 'tail_last', None))
        try:
            cfg.update(BASE_OFF)
            _bs = snapshot(hour)
            if _bs is not None:
                _bb = max(range(len(rows)), key=lambda i: _bs[2][i])
                _base = {'pick': rows[_bb]['label'], 'p': round(_bs[2][_bb], 4), 'pred': round(_bs[0], 2), 'sd': round(_bs[1], 2),
                         'ours': [round(x, 4) for x in _bs[2]], 'bet': best_bet(rows, _bs[2]), 'off': sorted(BASE_OFF)}
        except Exception as e:
            print('%s control lock failed: %s' % (cfg['key'], str(e)[:80]))
        finally:
            cfg.update(_kp)
            _pull_at.clear(); _pull_at.update(_sv[0]); _mpull_at.clear(); _mpull_at.update(_sv[1]); _TL.tail_last = _sv[2]
        fresh = fresh_peaks or {}
        fadj_fresh = None
        if fresh:
            v = [fresh[m] - biases[m] for m in fresh if biases.get(m) is not None]
            if v:
                fadj_fresh = statistics.mean(v)
                if yday is not None:
                    fadj_fresh -= SWING_DAMP * max(0.0, fadj_fresh - yday)
                if fl is not None:
                    fadj_fresh = max(fadj_fresh, fl)
        return {
            'at': now.strftime('%Y-%m-%dT%H:%M') + ' ' + cfg.get('tzlabel', 'ET'),
            'pick': rows[best]['label'], 'ticker': rows[best]['ticker'],
            'p': round(ps[best], 4), 'pred': round(pred, 2), 'sd': round(sd, 2),
            'as_of': '%02d:00 %s' % (hour, cfg.get('tzlabel', 'ET')),
            'params': params_of(cfg),
            'base': _base,     # the same lock under the 11-17 settings (see THE CONTROL)
            # what the public-forecast pull did: the court in tune.py replays other strengths from pred - lift
            'pull': _pull_at.get(hour),
            # what the market pull did: w, the market's centre, the shift (the court replays other weights)
            'mpull': _mpull_at.get(hour),
            # the tail margin in force and the brackets it reached; the court un-mixes 'ours' with these
            'tail': _tail,
            # the hour the PRICES were read. A lock is rebuilt as-of its own
            # hour, but the market quotes can only ever be live ones -- so if the
            # run happens well after the lock hour the forecast is honest and the
            # prices are not, and the head-to-head must skip that day.
            'priced_at': now.hour,
            'bias': round(bias, 2),
            'obs_at_lock': fl,
            'market_pick': rows[mbest]['label'], 'market_p': rows[mbest]['mid'],
            # the day-old run's answer, recorded for comparison -- see fresh_runs()
            'dayahead_peaks': fresh or None,
            'dayahead_pred': round(fadj_fresh, 2) if fadj_fresh is not None else None,
            # bounds are stored with the lock so a past day can be scored even
            # if the live ladder has since changed shape
            'ladder': [{'label': r['label'], 'lo': r['lo'], 'hi': r['hi'],
                        'ours': round(p, 4), 'market': r['mid'], 'cal': round(c, 4)}
                       for r, p, c in zip(rows, ps, calib_shadow(ps))],
            # what would actually have been staked, at the prices on the screen
            # at this moment. Only counted later if those prices were live -- see
            # priced_on_time().
            'bet': best_bet(rows, ps),
            'book': lock_book(rows, ps),
            # what the plan would have been, graded at settlement for the edge court
            'shadow': withheld(rows, ps, 'lock'),
            # the blended ladders' bets, shadow only (see BLEND_SHADOW_WS)
            'blend_bets': blend_bets(rows, ps),
        }

    # INTRADAY PRICE TRAIL.  Kalshi's candlestick endpoint 404s, so there is no
    # way to recover how a day's prices moved -- which means the question "when
    # is the market slowest to update, i.e. when is our edge biggest" cannot be
    # answered from history.  So record it going forward: one row per hour with
    # the market's mids, our probabilities and the state of the day.  After a
    # few weeks this is the dataset that answers when to act.
    trail = entry.setdefault('trail', [])
    if not trail or trail[-1].get('h') != now.hour:
        trail.append({
            'h': now.hour,
            'pred': round(pred, 2), 'sd': round(sd, 2),
            'obs': obs_far,
            'ours': [round(p, 3) for p in ps],
            'mkt': [r['mid'] for r in rows],
            # the size of the best available edge at this hour. Prices alone
            # cannot answer "when should the bet go on" -- this can.
            'edge': (lambda b: round(b['ev'], 4) if b else None)(best_bet(rows, ps)),
            # the market pull's shift and weight at this hour (the evening court replays other weights from pred - mps)
            'mps': round(_mp_live, 2), 'mw': mkt_w(cfg, now.hour, now.month, climb_of(obh.get(tkey), now.hour)),
            # the published forecasts as of this hour, judged forward
            'twc_fc': _twcf, 'nws_fc': _nwsf,
        })
        del trail[:-24]

    # TWO locks, both well before the 11:59pm close, because they answer
    # different questions.  The noon lock is the honest forecast -- the peak is
    # still hours away -- and it is what the skill record scores.  The 18:00
    # lock is the call worth acting on: by then the day has largely resolved
    # and backtested bracket accuracy jumps from 40/68 to 53/68.
    if 'lock' not in entry and now.hour >= LOCK_HOUR:
        L = make_lock(LOCK_HOUR)
        if L:
            entry['lock'] = L
            print('%s LOCKED %s (as of %s): %s (%.0f%%), market %s (%.0f%%)'
                  % (cfg['key'], tkey, L['as_of'], L['pick'], 100 * L['p'],
                     L['market_pick'], 100 * L['market_p']))
    if cfg.get('kind') != 'low' and 'fav' not in entry and FAV_H0 <= now.hour < FAV_H1:
        try:
            _fb = fav_bet(rows, ps)
        except Exception as _e:
            _fb = None; print('%s fav paper bet: %s' % (cfg['key'], _e))
        if _fb:
            entry['fav'] = {'at': now.strftime('%Y-%m-%dT%H:%M') + ' ' + cfg.get('tzlabel', 'ET'), 'pick': _fb['label'],
                            'market_pick': _fb['label'], 'shadow': _fb}
            print('%s PAPER fav %s: YES %s at %.2f (ours %s, market %s)' % (cfg['key'], tkey, _fb['label'], _fb['price'], _fb['q'], _fb['mkt']))
    if 'final' not in entry and now.hour >= FINAL_HOUR:
        F = make_lock(FINAL_HOUR)
        if F:
            entry['final'] = F
            print('FINAL %s (as of %s): %s (%.0f%%)'
                  % (tkey, F['as_of'], F['pick'], 100 * F['p']))

    # ---- score any past locked day whose actual has since been published
    #
    # TRUTH BY DEFINITION.  The settled market itself says which bracket paid,
    # so use that rather than re-deriving it from an observation feed. Kalshi
    # resolves on the next-morning NWS Climate Report (CLI, 12:00-11:59 LST);
    # our observation source agrees with it on all 68 settled days checked, but
    # a 1 degF disagreement hides inside a 2 degF bracket, so agreement at the
    # bracket level is weaker evidence than it looks. Scoring on the settlement
    # is exact, and comparing our own figure against it turns any future drift
    # in the feed into a visible flag instead of a silent wrong record.
    # "pending" is any day not yet scored FROM A SETTLEMENT -- not merely a day
    # with no score. Built only for unscored days, the lookup came back empty on
    # every run once the record was full, so the re-examination loop below had
    # nothing to compare against and two wrong legacy days stood for weeks.
    pending = [k for k, h in hist.items()
               if k < tkey and 'lock' in h
               and (h.get('actual') is None or h.get('truth_source') != 'settlement')]
    settled_by_date = {}
    portal_official = {}
    if pending:
        try:
            for evk, lad in (_settled or fetch_settled(cfg)).items():
                try:
                    dk = datetime.datetime.strptime(evk.split('-')[1], '%y%b%d').date()
                except Exception:
                    continue
                w = next((r['label'] for r in lad if r.get('yes')), None)
                if w:
                    settled_by_date[dk.isoformat()] = w
            # THE PORTAL FIRST. For the last few pending days the exchange has
            # not settled, the portal's OFFICIAL figure is the same number
            # hours earlier. It scores the day through the day's own ladder;
            # the row stays re-examinable until the exchange's own settlement
            # confirms it (which it has on every day checked).
            for k in sorted(pending)[-4:]:
                if k in settled_by_date:
                    continue
                pd_ = portal_day(cfg, datetime.date(*map(int, k.split('-'))))
                if pd_.get('official') and pd_.get('max') is not None:
                    lad = (hist[k].get('lock') or {}).get('ladder') or []
                    ai = which(lad, pd_['max']) if lad and lad[0].get('lo', 'x') != 'x' else None
                    if ai is not None:
                        settled_by_date[k] = lad[ai]['label']
                        portal_official[k] = pd_['max']
                        daily[k] = pd_['max']
                        print('portal: %s official %.0f -> %s (exchange not yet settled)'
                              % (k, pd_['max'], lad[ai]['label']))
        except Exception as e:
            print('settled lookup failed (%s) -- falling back to observations' % e)

    # PROVISIONAL SCORES HAVE TO BE REVISITED.  The rulebook resolves on "the
    # first official non-preliminary report", and revisions after that are
    # explicitly not counted -- but a day is often scored here hours before
    # Kalshi settles it, off an observation that can still be revised. Freezing
    # that on first sight, which is what this loop did, meant a provisional
    # score stood forever even once the exchange said otherwise.
    #
    # So: a day scored from a SETTLEMENT is final and never touched again. A day
    # scored from an OBSERVATION is provisional and is re-examined every run
    # until the settlement appears, then rewritten to agree with it.
    # LEGACY ROWS TOO. Days scored before `truth_source` existed carry no
    # flag at all and were treated as final -- and two of them were wrong:
    # 2026-09-02 stood at 70 and 2026-09-03 at 83 while the exchange paid 71
    # and 84 (found 2026-09-06 by diffing the record against every settled
    # expiration_value). A row is final only once it has been scored from a
    # settlement; anything else is re-examined while a settlement exists.
    for k, h in hist.items():
        if k >= tkey or 'lock' not in h:
            continue
        was = h.get('actual')
        if was is not None and not (h.get('truth_source') != 'settlement'
                                    and settled_by_date.get(k)):
            continue
        a = daily.get(k)
        lad = h['lock'].get('ladder') or []
        if not lad or lad[0].get('lo', 'x') == 'x':
            continue                       # pre-bounds lock; nothing to score against
        truth = settled_by_date.get(k)
        ours = None
        if a is not None:
            ai = which(lad, a)
            ours = lad[ai]['label'] if ai is not None else None
        if truth is None:
            if ours is None:
                continue                   # neither settlement nor observation yet
            truth, h['truth_source'] = ours, 'observed'
            h['provisional'] = True
        else:
            # 'portal' = the settlement source's official figure, before the
            # exchange has posted; it is re-examined until the exchange agrees
            h['truth_source'] = 'portal' if k in portal_official else 'settlement'
            h.pop('provisional', None)
            if ours is not None and ours != truth:
                h['feed_mismatch'] = {'observed': a, 'observed_bracket': ours}
                print('FEED MISMATCH %s: settled %s but our observation %.1f says %s'
                      % (k, truth, a, ours))
        # what an upgrade actually changed, kept so a corrected day is visible
        # rather than silently different from what the record showed yesterday
        if was is not None:
            if h.get('actual_bracket') != truth or (a is not None and a != was):
                h['revised'] = {'from_bracket': h.get('actual_bracket'),
                                'from_actual': was, 'was_hit': h.get('hit')}
                print('REVISED %s: provisional %s (%.1f) -> settled %s (%.1f)'
                      % (k, h.get('actual_bracket'), was, truth,
                         a if a is not None else float('nan')))
            else:
                print('confirmed %s: settlement agrees with the provisional score' % k)
        h['actual'] = a
        h['actual_bracket'] = truth
        h['hit'] = (h['lock']['pick'] == h['actual_bracket'])
        h['market_hit'] = (h['lock']['market_pick'] == h['actual_bracket'])
        if h.get('final'):
            h['final_hit'] = (h['final']['pick'] == h['actual_bracket'])
        h['err'] = round(h['lock']['pred'] - a, 2) if a is not None else None
        g = grade_bet(h['lock'].get('bet'), truth)
        if g:
            h['bet_result'] = g
        if h.get('eve') and (h['eve'].get('bet') or h['eve'].get('shadow')):
            ge = grade_bet(h['eve'].get('bet'), truth)
            if ge:
                h['eve_result'] = ge
            h['eve_hit'] = (h['eve'].get('pick') == truth)
            h['eve_reversed'] = (h['eve'].get('pick') != h['lock'].get('pick'))
        if h['lock'].get('book'):
            h['book_results'] = []
            _num = _den = 0.0
            for b in h['lock']['book']:
                gb = grade_bet(b, truth)
                if gb:
                    h['book_results'].append(dict(gb, dir=b['dir'], label=b['label'],
                                                  price=b['price'], ev=b['ev']))
                    # what a dollar on this line, held to settlement, returned
                    w = float(b.get('kelly') or 0) or 1.0
                    _num += w * (((1.0 - b['price']) / b['price']) if gb.get('won') else -1.0)
                    _den += w
            if _den:
                h['plan_ret'] = round(_num / _den, 3)
            if g:
                print('  bet %s %s at %.0fc -> %s'
                      % (h['lock']['bet']['dir'], h['lock']['bet']['label'],
                         100 * h['lock']['bet']['price'], 'WON' if g['won'] else 'lost'))
        print('scored %s: actual %.0f -> %s | ours %s %s | market %s %s'
              % (k, a, h['actual_bracket'], h['lock']['pick'],
                 'HIT' if h['hit'] else 'miss', h['lock']['market_pick'],
                 'HIT' if h['market_hit'] else 'miss'))

    # THE CLIMATE REPORT MUST AGREE WITH THE SETTLEMENT (2026-09-13). The
    # record-flag bug ("103R") dropped every product carrying a record for
    # weeks and nothing complained, because a settled day scores from the
    # exchange whether or not the report parsed. So: for each day settled in
    # the last three, a parsed FINAL must exist and equal what the exchange
    # paid. Otherwise a FAILED line prints on every bake until it does -- the
    # watchdog reads the newest job log hourly and pages on that word.
    _deep_done = False
    for k, h in sorted(hist.items()):
        if h.get('truth_source') != 'settlement' or h.get('actual') is None:
            continue
        if k < (now.date() - datetime.timedelta(days=3)).isoformat() or k >= tkey:
            continue
        c = _cli.get(k) or {}
        if not (c.get('final') and c.get('max') is not None) and not _deep_done:
            # a missing final is more often a shallow fetch than a broken parser:
            # look forty versions deep once before saying anything
            _deep_done = True
            try:
                _cli = cli_read(cfg, deep=True)
            except Exception as e:
                print('%s cli deep refetch failed (%s)' % (cfg['key'], e))
            c = _cli.get(k) or {}
        if c.get('final') and c.get('max') is not None:
            if abs(float(c['max']) - float(h['actual'])) > 0.5:
                h['cli_check'] = {'ok': False, 'why': 'report %s vs settled %s' % (c['max'], h['actual'])}
                print('%s FAILED: climate report for %s says %s but the exchange settled %s'
                      % (cfg['key'], k, c['max'], h['actual']))
            else:
                h['cli_check'] = {'ok': True}
        else:
            h['cli_check'] = {'ok': False, 'why': 'no parsed final'}
            print('%s FAILED: no parsed climate-report final for %s (settled %s) -- product or parser changed'
                  % (cfg['key'], k, h['actual']))

    # normalise the flag across days scored before it existed, so "could this
    # still change" is answerable from the record alone
    for h in hist.values():
        if h.get('actual') is None or h.get('backtest'):
            continue
        if h.get('truth_source') == 'observed':
            h['provisional'] = True
        else:
            h.pop('provisional', None)

    scored = [h for h in hist.values() if h.get('actual') is not None and 'lock' in h]

    def is_interior(h):
        """Did the day settle in a bounded 2-degree bracket rather than an
        open-ended tail?  Tails are far easier to hit and flatter the score,
        so they are counted separately."""
        for r in (h.get('lock', {}).get('ladder') or []):
            if r['label'] == h.get('actual_bracket'):
                return r.get('lo') is not None and r.get('hi') is not None
        return False

    def tally(rows):
        e = [h['err'] for h in rows if h.get('err') is not None]
        inner = [h for h in rows if is_interior(h)]
        # WHAT WAS SAID NEXT TO WHAT HAPPENED (2026-09-13). A hit rate on its
        # own cannot say whether a bad week was the atmosphere or the model:
        # the first week live hit 11 of 24 city-days against ~74% backtested,
        # and the only way to read that was the stated odds -- ours averaged
        # 61%, the market's 69% on the same days, and the market hit 58%. Both
        # sides fell ~12 points short, which is a hard week, not a broken model.
        ps = [h['lock']['p'] for h in rows if (h.get('lock') or {}).get('p') is not None]
        mk = [h for h in rows if (h.get('lock') or {}).get('market_p') is not None]
        return {'n': len(rows), 'hits': sum(1 for h in rows if h.get('hit')),
                'mae': round(statistics.mean(abs(x) for x in e), 2) if e else None,
                'bias': round(statistics.mean(e), 2) if e else None,
                'interior_n': len(inner),
                'interior_hits': sum(1 for h in inner if h.get('hit')),
                'said': round(statistics.mean(ps), 3) if ps else None,
                'market_n': len(mk),
                'market_hits': sum(1 for h in mk if h.get('market_hit')),
                'market_said': (round(statistics.mean(h['lock']['market_p'] for h in mk), 3)
                                if mk else None)}

    live = [h for h in scored if not h.get('backtest')]
    record = tally(scored)
    # live days are the honest score: a decision written down before the fact.
    # backtested days reconstruct what the same model would have picked, from
    # the day-ahead run and a bias fitted only on days already past.
    record['live'] = tally(live)
    record['backtest'] = tally([h for h in scored if h.get('backtest')])
    # THE DRIFT BRAKE (2026-09-07): the last fourteen live days against the
    # backtest's hit rate. A city running a fifth behind sizes at half, a tenth
    # behind at three quarters, until it recovers. Needs five live days to say
    # anything; the panel's two-day gate covers the first week.
    try:
        cutoff = (now.date() - datetime.timedelta(days=14)).isoformat()
        l14 = [h for h in live if h.get('date', '') >= cutoff]
        bt = record['backtest']
        if len(l14) >= 5 and bt.get('n'):
            lh = sum(1 for h in l14 if h.get('hit')) / float(len(l14))
            bh = bt['hits'] / float(bt['n'])
            gap = bh - lh
            record['brake'] = {'f': 0.5 if gap >= 0.2 else 0.75 if gap >= 0.1 else 1.0,
                               'n': len(l14), 'live_hit': round(lh, 3), 'backtest_hit': round(bh, 3)}
    except Exception as e:
        print('brake: skipped (%s)' % e)
    # head-to-head only exists where a contemporaneous market price was captured
    def priced_on_time(h):
        L = h.get('lock') or {}
        pa = L.get('priced_at')
        if pa is None:
            return False              # older locks: provenance unknown, don't count
        try:
            return abs(int(pa) - int(str(L.get('as_of', '')).split(':')[0])) <= 1
        except Exception:
            return False
    h2h = [h for h in live if h.get('market_hit') is not None and priced_on_time(h)]
    record['vs_market'] = {'n': len(h2h),
                           'ours': sum(1 for h in h2h if h.get('hit')),
                           'market': sum(1 for h in h2h if h.get('market_hit'))}
    # P&L, on the same on-time-price rule as the head-to-head: a bet is only
    # real if the quote it was struck at was live when the lock was written.
    # a provisional day's outcome can still be rewritten by the settlement, and
    # the P&L is the one number that should never move backwards, so it counts
    # only days the exchange has actually resolved
    money = [h for h in live
             if h.get('bet_result') and priced_on_time(h) and not h.get('provisional')]
    # REDACTED DAYS STILL COUNT, THEY JUST CARRY NO MONEY. redact_money strips
    # `staked`/`pl` from every published grade but keeps `won`, and history is
    # reloaded from that published file -- so a reloaded row has a truthy
    # bet_result with no dollars in it. Indexing it crashed the whole bake
    # (2026-09-10, first run after the redaction shipped). Count the record off
    # `won`, sum only what is actually there.
    record['money'] = {
        'n': len(money),
        'wins': sum(1 for h in money if h['bet_result'].get('won')),
        'staked': round(sum((h['bet_result'].get('staked') or 0) for h in money), 2),
        'pl': round(sum((h['bet_result'].get('pl') or 0) for h in money), 2),
    }
    st = record['money']['staked']
    record['money']['roi'] = round(100.0 * record['money']['pl'] / st, 1) if st else None
    # the overnight plans, graded: does the evening draft pay, and how often
    # does the morning reverse it
    _eve = [h for h in hist.values() if h.get('eve_result') and h.get('actual') is not None]
    if _eve:
        _es = sum((h['eve_result'].get('staked') or 0) for h in _eve)   # redacted rows: 0
        record['eve'] = {'n': len(_eve), 'wins': sum(1 for h in _eve if h['eve_result'].get('won')),
                         'hits': sum(1 for h in _eve if h.get('eve_hit')),
                         'reversed': sum(1 for h in _eve if h.get('eve_reversed')),
                         'ret': round(sum((h['eve_result'].get('pl') or 0) for h in _eve) / _es, 3) if _es else None}

    # THE PUBLISHED FORECASTS, SCORED. Same days, same truth, same hour: our
    # morning number against TWC's own forecast and the NWS point forecast.
    # This is the forward study that no archive could run -- it measures
    # itself every run, and the panel prints it, so nobody has to remember.
    pub = [h for h in scored if h.get('published') and h.get('actual') is not None
           and h['published'].get('ours') is not None]
    def _mae(key):
        v = [abs(h['published'][key] - h['actual']) for h in pub if h['published'].get(key) is not None]
        return (round(statistics.mean(v), 2), len(v)) if v else (None, 0)
    def _hit(key):
        n = w = 0
        for h in pub:
            v = h['published'].get(key)
            if v is None:
                continue
            lad = (h.get('lock') or {}).get('ladder') or []
            if not lad or lad[0].get('lo', 'x') == 'x':
                continue
            i = which(lad, v)
            n += 1
            w += 1 if (i is not None and lad[i]['label'] == h.get('actual_bracket')) else 0
        return (w, n)
    lh = {}
    for h in scored:
        if h.get('backtest') or not h.get('live_picks') or not h.get('actual_bracket'):
            continue
        for hh, pick in h['live_picks'].items():
            e = lh.setdefault(hh, [0, 0])
            e[1] += 1
            e[0] += 1 if pick == h['actual_bracket'] else 0
    record['live_hours'] = lh
    record['published'] = {
        'n': len(pub),
        'ours': {'mae': _mae('ours')[0], 'hit': _hit('ours')},
        'twc': {'mae': _mae('twc')[0], 'n': _mae('twc')[1], 'hit': _hit('twc')},
        'nws': {'mae': _mae('nws')[0], 'n': _mae('nws')[1], 'hit': _hit('nws')},
        'since': min((h['date'] for h in pub), default=None),
    }

    # CALIBRATION.  The hit rate says how often the top pick lands. It does not
    # say whether the PROBABILITIES can be trusted -- and every bet on this panel
    # is sized off those probabilities, so calibration, not accuracy, is what has
    # to hold for the money to work. A stated 45% that happens 45% of the time is
    # a profitable number even though it loses more often than it wins.
    #
    # Measured over every cell of every scored ladder, not just the pick, because
    # the pick alone is 66 samples clustered at the confident end.
    cal_b = {}
    for h in scored:
        tb = h.get('actual_bracket')
        for r in (h.get('lock', {}).get('ladder') or []):
            p = r.get('ours')
            if p is None:
                continue
            b = min(9, int(p * 10))
            e = cal_b.setdefault(b, [0, 0, 0.0])
            e[0] += 1
            e[1] += 1 if r['label'] == tb else 0
            e[2] += p
    record['calibration'] = {
        'bins': [{'lo': round(b / 10.0, 1), 'n': v[0],
                  'said': round(v[2] / v[0], 3), 'happened': round(v[1] / v[0], 3)}
                 for b, v in sorted(cal_b.items())],
        # one number for the panel: how far the stated odds sit from reality,
        # weighted by how often each level is quoted
        'gap': round(sum(v[0] * abs(v[2] / v[0] - v[1] / v[0]) for v in cal_b.values())
                     / max(1, sum(v[0] for v in cal_b.values())), 3),
    }

    fin = [h for h in scored if h.get('final_hit') is not None]
    record['final'] = {'n': len(fin), 'hits': sum(1 for h in fin if h['final_hit']),
                       'hour': FINAL_HOUR}
    # days scored off an observation because Kalshi had not settled them yet.
    # They are in the accuracy tally but can still be rewritten.
    record['provisional'] = sum(1 for h in scored if h.get('provisional'))

    # WHAT WAS ACTUALLY DONE, as opposed to what was suggested.
    api_rows = fetch_fills(cfg, ticker_cache)
    manual = load_trades(cfg['key'])
    if api_rows is None:
        rows_in = manual                      # no credentials: the CSV is the ledger
    else:
        # both, deduped: a fill logged by hand and then imported should count once
        seen = set((r['date'], r['side'], r['lo'], r['hi'], round(r['price'], 2))
                   for r in api_rows)
        rows_in = api_rows + [r for r in manual
                              if (r['date'], r['side'], r['lo'], r['hi'],
                                  round(r['price'], 2)) not in seen]
    tr_done, tr_open = score_trades(rows_in, hist)
    # execution against the plan (needs the trail; fills before it are not counted)
    try:
        _lab = {}
        for r in rows:
            _lab[(r.get('lo'), r.get('hi'))] = r['label']
        for h in hist.values():
            for r in ((h.get('lock') or {}).get('ladder') or []):
                _lab.setdefault((r.get('lo'), r.get('hi')), r.get('label'))
        _ex = execution_score(cfg, rows_in, lambda lo, hi: _lab.get((lo, hi)))
        if _ex:
            record['execution'] = _ex
            try:
                _fr = fee_ratio(cfg, rows_in)
                if _fr:
                    record['execution']['fee_ratio'] = _fr
            except Exception as e:
                print('fee ratio: skipped (%s)' % e)
    except Exception as e:
        print('execution: skipped (%s)' % e)
    if tr_done or tr_open:
        staked = sum(t['contracts'] * t['cost'] for t in tr_done)
        pl = sum(t['pl'] for t in tr_done)
        record['real'] = {
            'n': len(tr_done), 'wins': sum(1 for t in tr_done if t['won']),
            'staked': round(staked, 2), 'pl': round(pl, 2),
            'roi': round(100 * pl / staked, 1) if staked else None,
            'open': len(tr_open),
            'recent': [{'date': t['date'], 'side': t['side'], 'range': t['bracket'],
                        'price': t['price'], 'contracts': t['contracts'],
                        'won': t['won'], 'pl': t['pl']}
                       for t in sorted(tr_done, key=lambda x: x['date'])[-8:]],
        }
        print('real trades: %d scored, %+.2f on $%.2f staked (%d still open)'
              % (len(tr_done), pl, staked, len(tr_open)))
    # DISCIPLINE: the noon plan held to settlement against what was actually
    # done. Both weekend losses (2026-09-05/06) came from acting against the
    # sheet's number, not from the number; this makes that a daily figure.
    try:
        _fills_by_day = {}
        for t in (tr_done if (tr_done or tr_open) else []):
            f = _fills_by_day.setdefault(t['date'], {'pl': 0.0, 'staked': 0.0})
            f['pl'] += t['pl']; f['staked'] += t['contracts'] * t['cost']
        _plan_days = sorted(k for k, h in hist.items() if h.get('plan_ret') is not None)
        if _plan_days or _fills_by_day:
            _by = []
            for k in sorted(set(_plan_days) | set(_fills_by_day))[-10:]:
                _by.append({'date': k, 'plan_ret': hist.get(k, {}).get('plan_ret'),
                            'fills_pl': round(_fills_by_day.get(k, {}).get('pl', 0.0), 2) if k in _fills_by_day else None,
                            'fills_staked': round(_fills_by_day.get(k, {}).get('staked', 0.0), 2) if k in _fills_by_day else None})
            record['discipline'] = {
                'days': len(_plan_days),
                'plan_ret': round(sum(hist[k]['plan_ret'] for k in _plan_days) / len(_plan_days), 3) if _plan_days else None,
                'plan_wins': sum(1 for k in _plan_days if hist[k]['plan_ret'] > 0),
                'by_day': _by,
            }
    except Exception as e:
        print('discipline: skipped (%s)' % e)
    # END OF DAY REVIEW. Written from the day's own numbers once it has settled
    # (or from the preliminary report after the local day is over), replaced
    # each night, shown at the bottom of RECORD (user, 2026-09-06: "critical
    # takeaways the system can learn from"). Rules, not opinions: every line
    # names a measured thing and what the model does about it.
    try:
        record['review'] = compose_review(cfg, hist, obh, _cli, _fills_by_day if '_fills_by_day' in dir() else {}, now, record)
    except Exception as e:
        print('review: skipped (%s)' % e)
    # These were hardcoded from a refit and went stale the moment the model
    # improved: the file advertised 40/68 and MAE 1.44 long after the fresh-run
    # switch had taken it to 48/66 and 1.04, understating itself by 14 points.
    # Compute them instead, from the same ladders the record is built on.
    br, ll = [], []
    for h in scored:
        tb = h.get('actual_bracket')
        for r in (h.get('lock', {}).get('ladder') or []):
            p = r.get('ours')
            if p is None:
                continue
            o = 1 if r['label'] == tb else 0
            br.append((p - o) ** 2)
            if o:
                ll.append(-math.log(max(p, 1e-9)))
    ds = sorted(h['date'] for h in scored)
    record['measured'] = {
        'brier': round(statistics.mean(br), 4) if br else None,
        'logloss': round(statistics.mean(ll), 3) if ll else None,
        'bracket': '%d/%d' % (record['hits'], record['n']),
        'mae': record['mae'],
        'window': ('%s..%s' % (ds[0], ds[-1])) if ds else None,
        'lock_hour': LOCK_HOUR,
        'offset': HOURLY_PEAK_OFFSET, 'offset_sd': OFFSET_SD, 'offset_n': off_n,
    }

    # trails are per-hour rows and only useful while recent; drop the old ones
    # so the file the page downloads does not grow without bound
    # THE PUBLISHED FORECASTS, KEPT PAST THE TRAIL. The trail lives 14 days;
    # the question "does TWC's own 8 AM forecast beat ours against TWC's own
    # settlement" needs months. So the first morning reading with a published
    # forecast (7-9 AM local) is stamped on the day's row permanently, three
    # numbers, and the record scores it below. Nothing here feeds the pick.
    # THE LIVE CURVE, HOUR BY HOUR. The archive replay says accuracy is flat
    # from 7 to 11 AM, but the archive holds each day's best run; live, 8 AM
    # sees the overnight runs and 11 AM the morning ones. Each hour's top pick
    # is stamped from the trail before the trail is trimmed, and scored below.
    #
    # RUNS TO 5 PM (user 2026-09-10: "the market gets wild in those hours").
    # It stopped at 1 PM because it was built as a MORNING curve, and the
    # afternoon is where the money actually moves -- the hours when the peak
    # is landing and the book reprices hardest. The trail already held 14-23,
    # so nothing new is recorded; this only stops discarding it, and the days
    # still carrying a trail backfill on the first run.
    #
    # READ THE LATE HOURS DIFFERENTLY. A 4 PM pick has seen most of the day's
    # observed max, so a high hit rate there is partly the day having already
    # happened rather than forecast skill. The morning hours are the forecast;
    # the afternoon ones are how fast the sheet converges once the peak is in.
    for k, h in hist.items():
        tr = h.get('trail') or []
        if not tr:
            continue
        lp = h.setdefault('live_picks', {})
        lad = (h.get('lock') or {}).get('ladder') or []
        for t in tr:
            hh = t.get('h')
            if hh is None or not (7 <= hh <= 17) or str(hh) in lp:
                continue
            ours = t.get('ours') or []
            if ours and lad and len(lad) == len(ours):
                lp[str(hh)] = lad[max(range(len(ours)), key=lambda i: ours[i])]['label']
    for k, h in hist.items():
        if 'published' in h or not h.get('trail'):
            continue
        for t in h['trail']:
            if 7 <= (t.get('h') or -1) <= 9 and (t.get('twc_fc') is not None or t.get('nws_fc') is not None):
                h['published'] = {'h': t['h'], 'twc': t.get('twc_fc'), 'nws': t.get('nws_fc'),
                                  'ours': t.get('pred')}
                break
    # THE HOURLY TRAIL IS KEPT 90 DAYS (2026-10-19, was 14). It is the only per-hour record of ours against the
    # market inside the public file, and 14 days was too short to measure anything hourly on (the morning-blend
    # question needed 40). The newest TRAIL_FULL_DAYS keep every field; older days keep the core of each hour --
    # h, pred, sd, obs, ours, mkt -- and drop what is either derivable (edge) or already kept once a day
    # (twc_fc/nws_fc live on in `published`). Measured on the 10-19 file: 3.1 KB a day in full, 2.4 KB compact, so
    # the steady state is about +180 KB raw (~+20 KB gzipped) over the 255 KB file. No positions or money are in it.
    order = sorted(hist, reverse=True)
    full, keep = set(order[:TRAIL_FULL_DAYS]), set(order[:TRAIL_KEEP_DAYS])
    for k, h in hist.items():
        if 'trail' not in h:
            continue
        if k not in keep:
            del h['trail']
        elif k not in full:
            h['trail'] = [{f: t[f] for f in TRAIL_CORE if f in t} for t in h['trail']]

    doc = {
        # `now` is local_now(cfg) -- the clock where the market SETTLES, not
        # Eastern. This said ' ET' for every city, so Los Angeles stamped
        # "06:56 ET" at 09:56 ET and the file read three hours stale when it
        # had just been written. cfg['tzlabel'] is the right label and is
        # already used correctly two lines down.
        'updated': now.strftime('%Y-%m-%dT%H:%M') + ' ' + cfg.get('tzlabel', 'ET'),
        # ...and an unambiguous one beside it, so nothing downstream has to
        # infer an offset from a two-letter suffix to work out an age.
        'updated_utc': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
        # when the run STARTED, so the panel can measure dispatch-to-landing
        'started_utc': RUN_STARTED,
        # the keyed TWC API's last refusal, so the next run skips it for TWC_BACKOFF_H (see twc_keyed_ok)
        'twc_dead': (dict(_TWC_DEAD) if _TWC_DEAD.get('at') else None),
        'today': {
            'date': tkey, 'event': event_ticker(cfg, today),
            'tz': cfg.get('tzlabel', 'ET'), 'market': cfg.get('label', ''),
            'close': rows[0]['close'],
            'settles': '%s (%s) via The Weather Company' % (cfg.get('city', ''), cfg.get('cli', '')),
            'state': market_state(cfg, rows, now),
            'pred': round(pred, 2), 'sd': sd, 'bias': round(bias, 2),
            'bias_days': nb, 'sd_days': nsd,
            'obs_so_far': obs_far, 'obs_through': obs_hr,
            'obs_peak_hour': obs_peak_hour, 'obs_peak_read': obs_peak_read,
            # today's hourly readings so far, [hour, degF], for the panel to draw
            # beside the replayed day's curve
            'obs_hours': [[h, round(v, 2)] for h, v in sorted(_day_obs.items())],
            # WHAT THE EXCHANGE IS SETTLING ON, next to what the station read.
            # The panel shows both, because the gap is the thing worth seeing
            # and it is not small: Chicago ran +4.0 the day this was wired in,
            # New York +2.0 on the afternoon that made the case for it.
            'six_max': _six, 'six_window': SIX_WINDOW.get(cfg['key']),
            'dsm': _dsm, 'manh': _manh,
            # the centre in parts (models, the NWS/NBM pull, the market pull, the floor) and the tuner's standing
            'centre': _centre, 'tuner': tuner_summary(cfg),
            'own5_max': _own5, 'own5_station': OWN5.get(cfg['key']),
            'apt_max': _aptmax, 'twc_corroborated': _twc_corr,
            'model_resid': model_resid,
            # the afternoon read: how much of the market's number to fold into
            # the sell/hold verdict at this hour (1 = ours alone)
            'blend_w': measured_blend(cfg, now.hour),
            # THE REPORT THE DAY IS ACTUALLY SETTLED ON. Verified against the
            # exchange's own expiration_value on 112 of 112 settled days. The
            # panel leads with this; everything else on screen is an estimate of
            # it. `cli_final` false means the preliminary, whose window closes at
            # 4 PM local and which is wrong about 1 New York day in 3.
            # the settlement source's own view of today and yesterday
            'portal': _portal_today, 'portal_yday': _portal_yday,
            'cli_max': (_cli.get(tkey) or {}).get('max'),
            'cli_final': (_cli.get(tkey) or {}).get('final'),
            'cli_at': (_cli.get(tkey) or {}).get('at'),
            'twc_max': _twc.get('max'), 'twc_now': _twc.get('now'), 'twc_src': _twc.get('src'),
            'twc_fc': _twcf, 'nws_fc': _nwsf,
            'twc_gap': (round(_twc['max'] - rmax, 1)
                        if _twc.get('max') is not None and rmax is not None
                        else None),
            # the day's warming is finished and the high is already on the board.
            # Whatever spread is left is only doubt about where between two METARs
            # the true peak fell -- and the exchange settles on the official
            # reading, which it can see and this cannot. There is no edge to have
            # on a day that has already happened, however the arithmetic looks.
            'day_over': bool(binding_now),
            # the temperature right now, as opposed to the day's peak so far
            'now_temp': round(ob_last[0][1], 2) if ob_last else None,
            'now_at': ob_last[0][0][11:16] if ob_last else None,
            'fc_peak': round(fpeak, 2) if fpeak is not None else None,
            'peak_hour': peak_hour,
            'peak_done': peak_done, 'day_decided': day_decided, 'straddle': _bs,
            'context': day_context(daily, fcm, biases, today),
            # the afternoon table's row for the report in hand (see climb_now),
            # and the weight the ladder gave it this bake (0 = plain forecast)
            'climb': _climb_now, 'emp_w': round(emp_w, 2),
            'own5_gap': _gap5,
            'ours': [round(p, 4) for p in ps],
            'pick': rows[best]['label'], 'p': round(ps[best], 4),
            'market_pick': rows[mbest]['label'], 'market_p': rows[mbest]['mid'],
            'agree': best == mbest,
            # the rung's own ticker travels with it, so the panel can match a
            # holding to a row exactly. Without it the page would have to decode
            # KXHIGHNY-26SEP05-B79.5 and -T79 back into bounds, and the T form
            # does not record its direction -- a guess where an identity is
            # available. Public either way: it is the exchange's own name for a
            # market anyone can look up.
            'ladder': [{'label': r['label'], 'lo': r['lo'], 'hi': r['hi'],
                        'ticker': r.get('ticker'),
                        'bid': r['bid'], 'ask': r['ask'],
                        'nbid': r['nbid'], 'nask': r['nask'],
                        'ysize': r['ysize'], 'nsize': r['nsize'], 'market': r['mid'],
                        'ours': round(p, 4), 'vol': r['vol'], 'oi': r.get('oi')}
                       for r, p in zip(rows, ps)],
            'locked': entry.get('lock'), 'final': entry.get('final'),
            'final_hour': FINAL_HOUR,
            # what is measured about timing, and how much of the other half
            # (when the MARKET is slow) we have collected so far
            # MEASURED, when price_study.py has been run: what a bet placed at
            # each hour actually returned, against the market's own quotes on
            # settled days. Falls back to the assumed accuracy curve otherwise.
            'exit': measured_exit(cfg),
            'bet': best_bet(rows, ps),
            # the edge court's ruling, and the bet it is withholding (see edge_court)
            'edge_gate': EDGE_GATE.get((cfg['key'], 'lock')),
            # the court for bets against our own pick (see against_pick)
            'edge_gate_against': EDGE_GATE.get((cfg['key'], 'lock-against')),
            'shadow_bet': withheld(rows, ps, 'lock'),
            'picks_agree': picks_agree(rows, ps),
            'calib': _CALIB.get(cfg['key']) or None,
            'edge_floor': {'min': EDGE_FLOOR, 'priced': EDGE_FLOOR_PRICED, 'price': EDGE_PRICE},
            # which distribution priced the open-day ladder (kernel.json ruling)
            'kernel': ({'k': _kc['k'], 'pool': _kc['pool'], 'n': _kc.get('n'), 'applied': not binding_now}
                       if (_kc := kernel_court(cfg)) else None),
            'max_disagree': MAX_DISAGREE,
            'regime': metar_regime(cfg),
            'brake': record.get('brake'),
            'twc_in': twc_in,
            'params': params_of(cfg),
            # the live plan-stability figure once the bake trail has two weeks
            # (trail_study.py); the panel prefers it over the archive replay
            'flip_live': (lambda st: ({'rate': round(1 - st['stable_to_11'][0] / float(st['stable_to_11'][1]), 3),
                                       'n': st['stable_to_11'][1], 'days': st['n_days']}
                                      if st and st.get('n_days', 0) >= 14 and (st.get('stable_to_11') or [0, 0])[1] >= 10 else None))(
                (lambda f: (json.load(open(f)).get('cities', {}).get(cfg['key'], {}).get('summary') if os.path.exists(f) else None))(os.path.join(HERE, 'trail_study.json'))),
            # how often the mid-morning runs move the pick between 8 and 11,
            # and what each hour's bet returned on those days (price_study)
            'flip': (((_STUDY[0] if _STUDY else None) or {}).get('flip_by_market') or {}).get(cfg['key']),
            # whether the hour study above is this market's own or a fallback
            # (price_study by_market), so the panel can label it honestly
            'hours_own': bool(((_STUDY[0] if _STUDY else None) or {}).get('by_market', {}).get(cfg['key'])),
            # the live record's own hour curve, once it has LIVE_HOURS_MIN_DAYS days (live_hours.json); the sheet prefers it
            'by_hour_live': live_hours_curve(cfg),
            'by_hour': measured_hours(cfg) or [
                {'h': h, 'acc': HOUR_ACC[h], 'sd': SD_FALLBACK.get(h)}
                for h in sorted(HOUR_ACC)],
            'lock_hour': LOCK_HOUR,
            # the panel renders these rather than hardcoding them: the prose had
            # already drifted from the constants twice after a refit
            'damp': SWING_DAMP, 'bias_days': BIAS_K, 'bias_hl': cfg.get('bias_hl'),
            'resid_days': RESID_M,
            # deep link straight to today's event, so the panel is one click
            # from actually placing the bet
            'link': (cfg['url'] + '/' + event_ticker(cfg, today).lower())
                    if cfg.get('url') else None,
            'n_models': len(models_for(cfg)),
            # each run's own peak for today, bias removed: the panel's timing
            # gate reads their spread (agreeing runs = a steady pick)
            'models': {m: round(max((fc.get(tkey) or {}).values()) - biases[m], 1)
                       for m, fc in fcm.items() if fc.get(tkey) and biases.get(m) is not None},
            'trail_days': sum(1 for h in hist.values() if h.get('trail')),
            'tomorrow': tom,
        },
        'record': record,
        'history': sorted(hist.values(), key=lambda h: h['date'], reverse=True)[:120],
    }

    if dry:
        print(json.dumps(doc['today'], indent=2)[:2600])
        print('\nrecord:', json.dumps(record))
        # BV_DRY_OUT=/path/KEY.json writes the whole document a dry run would
        # have published, so a change can be inspected (and previewed on the
        # panel) without touching the live files or sending alerts
        if os.environ.get('BV_DRY_OUT'):
            with open(os.environ['BV_DRY_OUT'].replace('KEY', cfg['key']), 'w') as f:
                json.dump(doc, f, separators=(',', ':'))
        return 0
    redact_money(doc)
    with open(OUT, 'w') as f:
        json.dump(doc, f, separators=(',', ':'))
    # the bake trail, appended for the workflow to push to R2
    try:
        row = trail_row(doc, now); row['k'] = cfg['key']
        tdir = os.path.join(HERE, 'trail_out'); os.makedirs(tdir, exist_ok=True)
        with open(os.path.join(tdir, '%s_%s.jsonl' % (cfg['key'], tkey)), 'a') as tf:
            tf.write(json.dumps(row, separators=(',', ':')) + '\n')
    except Exception as e:
        print('trail row skipped (%s)' % e)
    print('wrote %s (%d scored days) -- %s'
          % (OUT, record['n'], timing_report()))
    # a one-line digest for the panel's other-cities table, so seven markets
    # cost one fetch rather than seven
    t = doc['today']
    st_now = t.get('state') or {}
    decided = (t.get('p') or 0) >= 0.95 or (t.get('sd') is not None and t['sd'] <= 0.4) \
              or bool(t.get('day_over'))
    tradable = bool(rows) and st_now.get('status') == 'open' and not decided and gate_open('lock')
    bb = best_bet(rows, ps) if tradable else None
    take = book_value(rows, ps) if tradable else {'ev': 0.0, 'stake': 0.0, 'n': 0}
    return {'key': cfg['key'], 'city': cfg.get('city', cfg['key']),
            'baked': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
            'tzlabel': cfg.get('tzlabel'), 'link': t.get('link'),
            'date': t.get('date'), 'state': t.get('state'),
            'pred': t.get('pred'), 'sd': t.get('sd'),
            'pick': t.get('pick'), 'p': t.get('p'),
            'market_pick': t.get('market_pick'), 'agree': t.get('agree'),
            'obs': t.get('obs_so_far'), 'now_temp': t.get('now_temp'),
            'day_over': t.get('day_over'),
            # what is riding on this market right now, across every rung
            'pool': round(sum((r.get('oi') or 0) for r in rows), 0),
            'vol': round(sum((r.get('vol') or 0) for r in rows), 0),
            'bet': bb, 'take': take, 'file': cfg['out']}


def only_markets():
    """`--only ny_high[,chi_high]` runs a subset: the New York fast lane bakes
    Central Park alone every five minutes between the full 15-minute runs.
    Its digest is merged into the head file's list; the others are kept."""
    if '--only' not in sys.argv:
        return None
    keys = sys.argv[sys.argv.index('--only') + 1].split(',')
    return [c for c in MARKETS if c['key'] in keys]


def main():
    """Run every configured market. One market's outage must not stop the rest,
    and a market that throws leaves its previous file untouched rather than
    writing something half-built.

    Afterwards the digests are folded into the first market's file, so the page
    can show every city's best bet from the one fetch it already makes."""
    global BANKROLL
    bal = fetch_balance()
    if bal is not None and bal > 0:
        BANKROLL = round(bal, 2)
        print('bankroll: $%.2f, read from the exchange' % BANKROLL)
    else:
        print('bankroll: $%.2f (no balance available, using the default)' % BANKROLL)
    bad = 0
    digests = []
    RUN = only_markets() or MARKETS
    # THE EDGE FLOOR, from last night's study when it has the rows (guarded)
    try:
        _mf = measured_floor()
        if _mf:
            print('edge floor %s: %sc any price, %sc from %sc (%d rows%s)' % (
                'measured' if _mf['measured'] else 'defaulted', int(round(100 * _mf['min'])), int(round(100 * _mf['priced'])),
                int(round(100 * _mf['price'])), _mf['n'] or 0, ', CHANGED from the typed values' if _mf['changed'] else ''))
    except Exception as e:
        print('edge floor: typed values kept (%s)' % e)
    try:
        _mc = measured_cap()
        if _mc:
            print('disagreement cap measured: %d points (%d rows%s)' % (int(round(100 * _mc['cap'])), _mc['n'] or 0, ', CHANGED from the typed value' if _mc['changed'] else ''))
    except Exception as e:
        print('disagreement cap: typed value kept (%s)' % e)
    # THE TUNED SETTINGS (tune.py, weekly): applied only where a guarded replay
    # chose them; every lock stamps what was in force
    try:
        _tuned = json.load(open(os.path.join(HERE, 'tuned.json')))
        for cfg in RUN:
            a = (_tuned.get(cfg['key']) or {}).get('active')
            if a and (_tuned.get(cfg['key']) or {}).get('n', 0) >= 45:
                cfg.update({k: a[k] for k in ('skill', 'bias_hl', 'sd_mult', 'drop_worst', 'wind_regime', 'pub_pull', 'tail_margin', 'mkt_pull', 'mkt_pull_pm', 'mkt_pull_bind', 'mkt_pull_cold', 'mkt_pull_fast') if k in a})
                g = {k: a[k] for k in TUNABLE_GLOBALS if k in a}
                if g:
                    cfg['_globals'] = g
                print('%s tuned: %s' % (cfg['key'], a))
    except FileNotFoundError:
        pass
    except Exception as e:
        print('tuned.json skipped (%s)' % e)
    prev_markets = []
    if RUN is not MARKETS:
        print('fast lane: %s only' % ', '.join(c['key'] for c in RUN))
        # run_market rewrites the head file WITHOUT its markets list (main folds
        # that in afterwards), so the other cities' digests have to be read
        # before anything runs, or the fast lane folds in New York alone
        try:
            with open(os.path.join(HERE, '..', MARKETS[0]['out'])) as f:
                prev_markets = json.load(f).get('markets') or []
        except Exception:
            prev_markets = []

    # IN PARALLEL, since the roster went from seven markets to twenty. The work
    # is all waiting on sockets, and Open-Meteo from a GitHub runner stalls for
    # two or three minutes on a few cities every run (94s, 184s and 124s on the
    # 04:56Z run of 2026-09-06, seven cities, 7.5 minutes). Serial, twenty
    # cities would not fit the 15-minute cadence; four at a time they do.
    # Four, not twenty: the same host is behind most of the wait, and a burst
    # of sixty requests from one datacentre IP is how the stalls get longer.
    def one(cfg):
        _TL.log = []
        t0 = time.time()
        try:
            return run_market(cfg), None, _TL.log, time.time() - t0
        except Exception as e:
            return None, e, _TL.log, time.time() - t0
        finally:
            _TL.log = None

    got = {}
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(one, cfg): cfg['key'] for cfg in RUN}
        for f in cf.as_completed(futs):
            key = futs[f]
            d, err, lines, secs = f.result()
            _print('\n'.join(lines))
            if err is not None:
                _print('%s FAILED: %s: %s' % (key, type(err).__name__, err))
            _print('%s done in %.0fs' % (key, secs), flush=True)
            got[key] = (d, err)
    for cfg in RUN:
        d, err = got.get(cfg['key'], (None, RuntimeError('never ran')))
        if err is not None:
            bad += 1
        elif isinstance(d, dict):
            digests.append(d)
    # HOW INDEPENDENT ARE SEVEN CITIES, REALLY?
    # They share a model family and one bias method, so a bad synoptic day can
    # miss in several at once. Seven bets are only worth seven if their errors
    # are unrelated; measure it rather than assume it. Effective independent
    # bets = n / (1 + (n-1) * mean pairwise r), the standard correction for an
    # equicorrelated set.
    corr = None
    try:
        series = {}
        for d in digests:
            with open(os.path.join(HERE, '..', d['file'])) as f:
                hist = json.load(f).get('history') or []
            series[d['city']] = {h['date']: h['err'] for h in hist
                                 if h.get('err') is not None}
        rs = []
        names = sorted(series)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a, b = series[names[i]], series[names[j]]
                both = sorted(set(a) & set(b))
                if len(both) < 30:
                    continue
                xs = [a[k] for k in both]
                ys = [b[k] for k in both]
                mx, my = statistics.mean(xs), statistics.mean(ys)
                sx = math.sqrt(sum((v - mx) ** 2 for v in xs))
                sy = math.sqrt(sum((v - my) ** 2 for v in ys))
                if sx > 0 and sy > 0:
                    rs.append(sum((xs[t] - mx) * (ys[t] - my)
                                  for t in range(len(xs))) / (sx * sy))
        if rs:
            rbar = statistics.mean(rs)
            n = len(names)
            eff = n / (1 + (n - 1) * max(rbar, 0.0)) if n > 1 else 1.0
            corr = {'pairs': len(rs), 'mean_r': round(rbar, 3),
                    'max_r': round(max(rs), 3), 'cities': n,
                    'effective_bets': round(eff, 2)}
            print('cross-city error correlation: mean r %.3f over %d pairs '
                  '-> %.1f independent bets, not %d'
                  % (rbar, len(rs), eff, n))
    except Exception as e:
        print('correlation check failed: %s' % e)

    if digests and '--dry' not in sys.argv:
        head = os.path.join(HERE, '..', MARKETS[0]['out'])
        try:
            with open(head) as f:
                doc = json.load(f)
            if RUN is not MARKETS:
                # a subset ran: keep every other market's digest as it stood
                had = {m.get('key'): m for m in prev_markets}
                for d in digests:
                    had[d['key']] = d
                digests = [had[c['key']] for c in MARKETS if c['key'] in had]
            doc['markets'] = digests
            if corr:
                doc['correlation'] = corr
            # the day's fillable expectation, which is the number the whole
            # exercise is actually trying to maximise
            # A DAILY RISK BUDGET.  Each position is sized at quarter Kelly of
            # the WHOLE bankroll, which is right for one bet and badly wrong for
            # nineteen: unscaled they wanted $745 of a $500 pot. Kelly assumes
            # independent opportunities and these are not -- same models, same
            # bias method, seven cities under one synoptic pattern. So cap the
            # day's total exposure and scale every position to fit. Expected
            # dollars scale linearly with size, so the capped figure is simply
            # proportional -- and it is the honest one.
            bank, cap_frac = BANKROLL, 0.25
            raw_ev = sum((d.get('take') or {}).get('ev', 0) for d in digests)
            raw_st = sum((d.get('take') or {}).get('stake', 0) for d in digests)
            budget = bank * cap_frac
            scale = min(1.0, budget / raw_st) if raw_st > 0 else 1.0
            doc['take'] = {
                'ev': round(raw_ev * scale, 2), 'stake': round(raw_st * scale, 2),
                'raw_ev': round(raw_ev, 2), 'raw_stake': round(raw_st, 2),
                'scale': round(scale, 3),
                'n': sum((d.get('take') or {}).get('n', 0) for d in digests),
                'cities': sum(1 for d in digests if (d.get('take') or {}).get('n')),
                'cap': cap_frac,
            }
            print('take: $%.2f expected on $%.2f staked (%d positions, %d cities)%s'
                  % (doc['take']['ev'], doc['take']['stake'], doc['take']['n'],
                     doc['take']['cities'],
                     '' if scale >= 1 else ' -- scaled to %.0f%% of a $%.0f budget'
                     % (100 * scale, budget)))
            # SECOND WRITE PATH. This rewrites the head file after run_market
            # already redacted it, and doc['take'] above is sized off BANKROLL
            # -- so without this the money goes straight back in.
            redact_money(doc)
            with open(head, 'w') as f:
                json.dump(doc, f, separators=(',', ':'))
            print('folded %d market digests into %s' % (len(digests), MARKETS[0]['out']))
        except Exception as e:
            print('digest fold failed: %s' % e)
    return 1 if bad == len(RUN) else 0


if __name__ == '__main__':
    sys.exit(main())
