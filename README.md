# mpdq

Automatic MPD playlist or party mode creator to provide
weighted randomness while autoqueuing MPD
without relying on external services.

![mpdq logo](https://raw.githubusercontent.com/uriel1998/mpdq/master/mpdq-open-graph.png "logo")

![mpdq in action](https://raw.githubusercontent.com/uriel1998/mpdq/master/mpdq.gif "mpdq in action")
![mpdq in action](https://raw.githubusercontent.com/uriel1998/mpdq/master/mpdq2.gif "mpdq in action")

(The very pretty interface on the left is [rmpc, the Rusty Music Player Client.](https://rmpc.mierak.dev/))

## Contents
 1. [About](#1-about)
 2. [License](#2-license)
 3. [Prerequisites](#3-prerequisites)
 4. [Installation](#4-installation)
 5. [Setup](#5-setup)
 6. [Usage](#6-usage)
 7. [TODO](#7-todo)

***

## 1. About

`mpdq` is a auto-queing system for MPD to create a flexible and configurable
"party mode" effect with randomization and (re)discovery of your own music.
Inspired by the eclectic soundtracks of *Letterkenny*, *High Fidelity*,
*Doom Patrol*, and many more.
(In-depth explanation at [my blog](https://ideatrash.net/?p=121759)).

`mpdq` will autoqueue random tracks from your existing music library,
with per-genre weighting and simple defaults.

Because it uses `mpd`'s own data, new tracks and changes to your music library
will be incorporated when `mpd` is updated.

### Change from prior versions!

The program has been rewritten for simplicity and to avoid subprocesses; each run
will fill the queue up to the configured `queuesize`. Adding a self-contained idle
loop is still in the roadmap.

Station switching is also supported, including an interactive chooser when `fzf`
is available.

## 2. License

This project is licensed under the MIT License. For the full license, see `LICENSE`.

## 3. Prerequisites

These are probably already installed or are easily available from your distro on
linux-like distros:

* [mpd](https://www.musicpd.org/)
* [mpc](http://git.musicpd.org/cgit/master/mpc.git/)
* [shuf](https://linux.die.net/man/1/shuf)
* [grep](http://en.wikipedia.org/wiki/Grep)
* [bash](https://www.gnu.org/software/bash/)
* [wc](https://www.computerhope.com/unix/uwc.htm)
* `awk`
* `sed`
* `flock` (from util-linux)
* `tail`
* `mktemp`

Optional:

* [fzf](https://github.com/junegunn/fzf) for interactive station selection
* `ffprobe`, `exiftool`, or `eyeD3` for reading BPM metadata when a sticker is missing

`mpdq` now gets song length, album, and artist information directly from `mpd`
through `mpc`, so `ffmpeg`, `exiftool`, and `mp3info` are no longer required.

## 4. Installation

`mpdq` looks for its configuration in this order:

* `./mpdq.ini` in the script directory
* `./config/mpdq.ini` if `./config` exists and is writable
* `$XDG_CONFIG_HOME/mpdq/mpdq.ini`
* `~/.config/mpdq/mpdq.ini`

An example config:

```ini
musicdir=/directory/to/music
mpdserver=localhost
mpdport=6600
mpdpass=
songlength=15
bpm_range=0
bpm_reference=0
bpm_spread=20
queuesize=10
# in hours
rotate_time=8
no_replay_rotate=8
# in minutes
album_mins=15
artist_mins=15
# Genres to exclude from the below two checks
genres_exclude_album_check=Sound Clip,Classical
# set to 1 if mpdq cannot stat the same files MPD sees
remote=0
```

If `./local/state` or `./cache` exist and are writable in the script directory,
`mpdq` will prefer those for runtime files; otherwise it falls back to the XDG
state/cache locations.

## 5. Setup

### From the config file

`rotate_time` in the config file defines how long `mpdq` keeps the per-genre log
in hours -- and helps define how often each genre will be played.

`no_replay_rotate` defines how long you will *not* hear a particular track again
in hours, like how radio stations used to promise you would not hear the same
song twice in a workday. This checks the *track filename* not the *title*.

`album_mins` and `artist_mins` will *separately* define the minimum interval
*in minutes* before a specific album or artist will be played again. These should
be shorter than `no_replay_rotate`.

Album-artist labels `Various Artists`, `Soundtrack`, and `Score` are exempt
from the artist cooldown (case-insensitive), so unrelated compilations do not
block each other. Album and track repeat protection, and explicit station
exclusions, still apply.

`songlength` is the maximum song length, in minutes, that `mpdq` will consider
for queueing.

`genres_exclude_album_check` is a list of genres where the `album_mins` and
`artist_mins` checks will be *disabled*, for example, if you have a genre with
only one or two artists or albums in it.

If `remote=1`, `mpdq` will skip checking the local filesystem for the candidate
track. This is useful when `mpd` is remote or sees the library through a
different path than the machine running `mpdq`.

### Using BPM selection

BPM selection works within your station's genre, album, and artist selectors.
Choose a fixed reference to keep a station near its intended tempo, or use
last-track matching to favor smaller tempo changes between tracks. There is
no separate BPM command-line switch; configure it in `mpdq.ini` or a station
`.cfg` file, then run `mpdq` normally.

#### Quick start: a fixed reference BPM

To favor 120 BPM for all stations, add or update these entries in `mpdq.ini`:

```ini
bpm_reference=120
bpm_spread=20
bpm_range=0
```

Then run:

```bash
./mpdq
```

For a station-specific preference, keep the base `bpm_reference=0` and add
these lines alongside the existing selectors in, for example,
`config/DynTrance.cfg`:

```ini
Setting:BPM_REFERENCE=120
Setting:BPM_SPREAD=20
```

Activate the edited station so its settings are copied into `default.cfg`:

```bash
./mpdq -c DynTrance
```

Continue running `./mpdq` as usual. Editing a named station after activating
it requires activating it again. Settings affect newly queued tracks; tracks
already in the queue keep their positions.

Start with a spread of `20`. Try `10` for a stronger pull toward the reference,
or `30` for more variety. These are preferences rather than permitted ranges:
a spread of `20` does not exclude tracks more than 20 BPM from the target.

#### Last-track matching and disabling BPM selection

To follow the last queued track instead of a fixed target, use:

```ini
bpm_reference=0
bpm_range=10
```

The station equivalents are `Setting:BPM_REFERENCE=0` and
`Setting:BPM_RANGE=10`. This mode can drift over successive tracks, so use a
fixed reference when you want a persistent tempo anchor.

To disable both modes, set `bpm_reference=0` and `bpm_range=0`. Station settings
override the base values, so remove or zero any corresponding station overrides
and reactivate that station too. A positive reference takes precedence over
`bpm_range`; the two modes do not apply together.

#### BPM data and selection details

Both modes use existing BPM values rather than estimating tempo from audio.
To populate MPD's BPM stickers from file metadata, run the helper on a machine
where the music files are accessible, with its `mpdq.ini` pointing to the
correct music directory and MPD server:

```bash
./bpm_to_stickers.sh
```

You can limit processing to a directory relative to the MPD music directory:

```bash
./bpm_to_stickers.sh --dir "Rock/Industrial"
```

Once stored on MPD, those stickers can also be used by a remote `mpdq` instance.
Files without BPM metadata remain without a known tempo.

`bpm_range` enables BPM gating when set to a positive whole number, for example
`bpm_range=10` for tracks within 10 BPM of the last queued track. It defaults to
`0` (disabled). BPM is read from MPD's `bpm` stickers, which can be populated
with `bpm_to_stickers.sh`, including when `remote=1`. If the sticker is missing
and the file is locally accessible, `mpdq` checks its BPM metadata using
`ffprobe`, `exiftool`, or `eyeD3`, as selected by `musicinfo`, and saves valid BPM
values back to MPD's stickers. Tracks with missing or invalid BPM are allowed
through; an empty queue has no BPM restriction.
The range widens on unsuccessful selection retries and resets for each new
track. A station instruction file can override it with `Setting:BPM_RANGE=10`.

For a fixed tempo preference without a cutoff, set `bpm_reference` to a
positive whole-number BPM. `bpm_spread` controls how gently that preference falls
away; it defaults to `20`. Stations can override both:

```ini
Setting:BPM_REFERENCE=120
Setting:BPM_SPREAD=20
```

With this example, a 120 BPM candidate gets twice the preference of a 100 or
140 BPM candidate, and five times that of an 80 or 160 BPM candidate. The target
stays fixed as tracks are queued. A larger spread gives more variety; a smaller
spread gives a stronger pull toward the reference. `0` disables the reference.
Reference and spread accept whole numbers up to 999; spread must be positive.

Reference mode replaces the last-track `bpm_range` gate. For each selected
selector, it samples up to eight random tracks, applies the usual exclusions,
length and replay checks, then makes a weighted choice among the survivors.
Preference follows `1 / (1 + (distance / spread)^2)`, with a small positive floor.
Tracks with unknown BPM receive half the target's weight. No track is rejected
because of its BPM, so a sparse tempo pool does not itself trigger emergency
rotation or weaken repeat protection. Existing emergency rotation still applies
if the selector pool is exhausted by other checks. Sampling keeps lookup work
bounded; the reference is a preference, not a guarantee about every track.

### Instruction files

The behavior of `mpdq` is governed by simple instruction files, as many (or
few) as you desire. The location of the instruction file does not matter, and
may be specified on the command line with `-c` or `--config`. When used that
way with an explicit file path, `mpdq` copies it to `default.cfg`. Without an
instruction file, `mpdq` will just shuffle through your entire library with an
equal weight to each genre.

Each instruction file is a series of lines in the format `selector=weight` like so:

```
Default=1
Genre:Default=1
Album:Default=0
AlbumArtist:Default=0
Rock=3
Genre:Alternative=3
Album:1984=1
AlbumArtist:Van Halen=2
Classical=0

```

Bare entries like `Rock=3` are shorthand for `Genre:Rock=3`.

That "weight" is the *maximum* number of times that selector will be played in
the interval you put for `rotate_time` in the config file. `Default` is the
fallback weight for all selector types unless a type-specific default is
provided. `Genre:Default` overrides that fallback for genres, `Album:Default`
overrides it for albums, and `AlbumArtist:Default` overrides it for album
artists.

In the example above, all genres will be played a maximum of *1* time per `rotate_time`,
except Rock, which *may* be played *up to* three times per `rotate_time`,
`Genre:Alternative`, which may be played up to three times per `rotate_time`,
`Album:1984`, which may be played up to one time per `rotate_time`,
`AlbumArtist:Van Halen`, which may be played up to two times per `rotate_time`,
and Classical, which will *never* be played per `rotate_time`.

Additionally, the weight also increases the chance of that selector being selected
at all, so the configured "station" character is felt sooner instead of only
after the log has built up.

Instruction files may also optionally include setting overrides in the form:

```
Setting:ROTATE_TIME=60
Setting:NOREPLAY_ROTATE_TIME=90
Setting:ALBUM_MINS=20
Setting:ARTIST_MINS=10
```

Command-line overrides take priority over station settings.
If present, those values override the corresponding base config values for that
instruction file. `example_configs/example_mixed.cfg` shows a mixed instruction
file using selector entries together with `Setting:` overrides.

If an explicit non-default selector is given a weight of `0`, it acts as an
exclusion even when a track is found through another selector type. Default
weights of `0` only suppress selection for selectors that are not explicitly
included later.

This allows for both very eclectic selections (as with the example above) or
very focused selections, such as with the examples below:

```
Default=0
Industrial=1
Gothic=1

```

```bash
Default=0
AlbumArtist:Ministry=5
AlbumArtist:3TEETH=3
AlbumArtist:Aesthetic Perfection=5
Setting:ROTATE_TIME=30
Setting:NOREPLAY_ROTATE_TIME=90
Setting:ALBUM_MINS=6
Setting:ARTIST_MINS=5
```

Do notice how much smaller the setting times are; unless you have many artists in there, `mpdq` will quickly start looping even if there are many tracks for that album artist.  Beware of "Soundtracks" and "Various Artist" albums!



**Capitalization Does Not Matter**

`mpdq` can also create an example instruction file with *all* genres listed so
that you can check your genre names properly. It will not *hurt* to have all the
genres listed, but it is totally unneeded. The example file uses the bare
genre shorthand form. `-e` will enumerate the station configs visible to
`mpdq`, and `-x` will create the example default config as
`default_example.cfg`.

If the instruction `default.cfg` exists in the configuration directory, it will
automatically be used. If that file does not exist, the default value (`1`) will
be applied to all genres.

### Station files

Station files are just instruction files kept in the config directory as
named presets, for example `General_mix.cfg`.

`-c station_name` or `--config station_name` copies that station file to
`default.cfg`, nothing more.

`-s station_name` changes to that station, copies it to `default.cfg`, clears
the current song logs, optionally adds a random track from the `Bumper` genre,
and then fills the queue.

If `fzf` is installed, both `-s` / `--station` and station-style `-c` /
`--config` can also open an interactive chooser when the requested station is
not matched directly, or when they are given without an argument.

## 6. Usage

`mpdq [-c /path/to/file|--config /path/to/file|-c station_name|--config station_name][-s station_name|--station station_name][--album-mins MINUTES][--artist-mins MINUTES][-e|--enumerate][-f|--force][-h|--help][-l|--loud][--noreplay HOURS][-r|--reset][--rotate HOURS][-v|--version][-x|--example]`

`mpdq` has the following command line switches:

* `-c FILE`, `--config FILE` : Copy an explicit instruction file from any path to `default.cfg`
* `-c STATION`, `--config STATION` : Change to a station config by name, or choose interactively
* `-s STATION`, `--station STATION` : Change to a station config by name, or choose interactively
* `--album-mins MINUTES` : Override `album_mins` from the config file for the current run
* `--artist-mins MINUTES` : Override `artist_mins` from the config file for the current run
* `-e`, `--enumerate` : Enumerate the station configs visible to `mpdq`, one per line, excluding `default.cfg` and `default_example.cfg`
* `-f`, `--force` : Force MPD to have the right playback settings
* `-h`, `--help` : Show a short help message
* `-l`, `--loud` : Give more feedback to terminal (yes, this means the default is quiet mode)
* `--noreplay HOURS` : Override `no_replay_rotate` from the config file for the current run
* `-r`, `--reset` : Clear both played-song logs immediately
* `--rotate HOURS` : Override `rotate_time` from the config file for the current run
* `-v`, `--version` : Show the current `mpdq` version
* `-x`, `--example` : Create `default_example.cfg` in the config directory with all visible genres listed

It should be run as a single-run process or using `watch` (e.g. `watch -n 60 mpdq`).

The `--album-mins`, `--artist-mins`, `--noreplay`, and `--rotate` switches
change only the current run; they do not rewrite `mpdq.ini`.

With each run, `mpdq` will add tracks to the MPD queue until the queue reaches
`queuesize`, and then exit.

* If `mpdq.ini` is set up properly, you can do "random mode" by running `mpdq` by itself.
* If you have `default.cfg` set up as well, you can just run `mpdq` with no switches.
* If you want to set `default.cfg` from an instruction file anywhere on disk, use `-c /full/path/to/file.cfg`.

Because you define the hostname, it does *not* have to be on the same machine
running MPD. If `remote=0`, `mpdq` will still check file existence locally, so
you will need an identical music library structure. For example, I use a shared
NFS mount. If that does not apply, set `remote=1`.

`mpdq` logs what songs it has played, and will not repeat the same song, album,
or artist during the time periods specified in the config file. It does *not*
log songs played or added in any other way.

If `mpdq` exhausts all available options, it will do an emergency rotation of
both logs and tighten the effective lookback window further each time that
happens, resetting that emergency behavior once a valid song is selected.

`mpdq` will *not* add *any* tracks to the queue unless:

* random is **off**
* repeat is **off**
* consume is **on**

If you toggle any of those, then `mpdq` will do nothing.

### Advanced Usage

With single-run mode, `mpdq` reads from the instruction file with each run. This
means that you can create different instruction files and either copy them to
`default.cfg` or use the `-c` switch to change your upcoming (random-ish) music.


## 7. TODO

* Add loop back in
* Switch between loop mode and single-run mode
* Lighterweight way to handle log rotation, since I'm calling it frequently?
