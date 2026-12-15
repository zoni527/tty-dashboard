# tty-dashboard

A dashboard for a plain Linux console or any terminal: current weather ([wttr.in](https://wttr.in)),
a forecast from the Finnish Meteorological Institute (FMI), live public transport departures
in the Helsinki region (HSL), and whether the machines and services on your network are answering.
Made for giving an old laptop a new job.

```
 DASHBOARD                                  battery 87%   Sun 13 Dec  19:53:07
──────────────────────────────────────┬───────────────────────────────────────
 NOW (wttr)  Helsinki                 │ RAUTATIENTORI → east
        .-.      Light freezing rain  │  M2   Mellunmäki       2 min  19:56
       (   ).    -4(-10) °C           │  M1   Vuosaari         6 min  20:00
      (___(__)   ↙ 4 m/s              │  M2   Mellunmäki  +3  12 min  20:06
       ‘ * ‘ *   10 km                │  M1   Vuosaari        16 min  20:10~
      * ‘ * ‘    0.0 mm               │
──────────────────────────────────────┤
 FORECAST (FMI)  Helsinki             │
   20   23   02   05   08   11        │
   -4   -4   -5   -5   -6   -6  °C    │
    4    4    4    3    4    4  m/s   │
  0.0  0.0  0.0  0.0  0.0  0.2  mm/h  │
──────────────────────────────────────┴───────────────────────────────────────
 [1] Home  [2] Weather                       wttr 4 min  fmi 12 min  hsl 20 s
```

## Getting started
You need Linux and Python 3.11 or newer, no other packages. For departures, get a free API key
from the [Digitransit developer portal](https://portal-api.digitransit.fi) and save it in a file
only you can read. Without it, remove `departures` from the config.

```sh
mkdir -p ~/.config/tty-dashboard
cp config.example.toml ~/.config/tty-dashboard/config.toml    # then edit
python3 -m dashboard.fetch wttr fmi hsl checks
python3 -m dashboard                  # --cycle 20 switches pages every 20 s
```

Keys: `1`-`9` page, `c` cycling on/off, `q` quit.

The display never fetches anything itself, so let cron do it:

```
* * * * *  cd /path/to/tty-dashboard && python3 -m dashboard.fetch --due hsl checks wttr fmi
```

With `--due`, only sources older than their `refresh_minutes` are fetched (default: 1 for `hsl` and
`checks`, 30 for the others). Old data is thus refreshed within about a minute of a reboot or waking
up from sleep. A failed fetch is tried again after 5 minutes, or `refresh_minutes` if that's
shorter. Without `--due`, everything named is fetched right away.

## Reading the screen
- Departures: dimmed ones leave before you could walk to the stop (`walk_minutes`), yellow ones
  leave you 2 minutes or less to spare. `~` is a timetable time without real-time data, `+3` is
  3 minutes late (already included in the time shown).
- Homelab: each target from `[checks]` is `up` with its response time, or `DOWN` in red with the
  reason (`timeout`, `refused`, `unknown name`, `HTTP 502`). Down ones go to the top. There's no
  ping: it needs root on many systems, so check a TCP port such as SSH's instead.
- The footer shows how old the data is, red when it's older than `stale_minutes`.
- The header shows the battery level if there is one: yellow `ON BATTERY` without mains power, red
  below 20 %.

## How it works
- `fetch.py` calls a function in `sources.py` and saves the result as a JSON file. If that fails,
  the old file stays.
- `__main__.py` draws once a second from those files and never uses the network, so a slow API
  can't freeze it.
- `layout.py` decides where panes go for the terminal's size, `panes.py` draws them. Wide terminals
  get two columns, narrow ones a single one.

Tests: `python3 -m unittest`

## Data
Weather from [wttr.in](https://github.com/chubin/wttr.in), forecast from
[FMI open data](https://en.ilmatieteenlaitos.fi/open-data) (CC BY 4.0), departures from
[Digitransit](https://digitransit.fi/en/developers/) / HSL (CC BY 4.0).
