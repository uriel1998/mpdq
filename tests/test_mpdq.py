import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SOURCE = (Path(__file__).resolve().parents[1] / "mpdq").read_text()
FUNCTIONS = SOURCE[SOURCE.index("function loud()"):SOURCE.index("# Wherein we parse arguments")]
ARGUMENTS = SOURCE[SOURCE.index("init_config\n\nfor option"):]

SETUP = r'''
set -e
LOUD=0
ConfigFile="$TEST_DIR/mpdq.ini"
ConfigLogFile="$TEST_DIR/plays"
ConfigLogFile2="$TEST_DIR/tracks"
InstructionFile="$TEST_DIR/station.cfg"
StateDir="$TEST_DIR/state"
mkdir -p "$StateDir"
grep_bin=$(command -v grep)
MPDBASE=/music
MPD_HOST=localhost
MPD_PORT=6600
MPD_PASS=''
host_arg=localhost
REMOTE=1
SONGLENGTH=15
BPM_RANGE=0
BPM_REFERENCE=0
BPM_SPREAD=20
CurrentSongBpm=''
GenreDefaultPriority=1
AlbumArtistDefaultPriority=1
AlbumDefaultPriority=1
EMERGENCY_ROTATE=0
QUEUE_TIME_OFFSET=0
ARTIST_MINS=0
ALBUM_MINS=0
NUMSELECTORS=1
ChooseGenre=(Genre:Rock)
printf 'genres_exclude_album_check=Classical\n' > "$ConfigFile"
: > "$ConfigLogFile"
: > "$ConfigLogFile2"
mpc() {
    while [ $# -gt 0 ];do
        case "$1" in
            --host|--port|--format) shift 2 ;;
            *) break ;;
        esac
    done
    case "$1" in
        find)
            if [ "$2" == filename ];then
                printf '3:00§%s§%s§%s\n' "${CandidateAlbum:-Test Album}" "${CandidateArtist:-Test Artist}" "${CandidateGenre:-Rock}"
            else
                echo candidate.mp3
            fi
            ;;
        list) echo Rock ;;
    esac
}
'''


class MpdqTests(unittest.TestCase):
    def run_bash(self, script):
        with tempfile.TemporaryDirectory(prefix="mpdq-test-") as directory:
            result = subprocess.run(
                ["bash", "-c", FUNCTIONS + SETUP + script],
                env={**os.environ, "TEST_DIR": directory},
                capture_output=True, text=True, timeout=10,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_selector_identity_survives_veto_checks(self):
        self.run_bash(r'''
choose_next_song
grep -q '@Genre:Rock@Test Artist@#Test Album$' "$ConfigLogFile"
count_selector_plays Genre:Rock
[ "$TimesPlayed" == 1 ]
printf 'Album:Test Album=0\n' > "$InstructionFile"
: > "$ConfigLogFile"
if selector_is_eligible Genre:Rock;then exit 1;fi
''')

    def test_album_and_track_replay_checks(self):
        self.run_bash(r'''
now=$(date +%s)
ALBUM_MINS=30
CandidateAlbum='Test Album [Live]'
printf '%s@@@/music/other.mp3@Genre:Rock@Other Artist@#%s\n' "$now" "$CandidateAlbum" > "$ConfigLogFile2"
if selector_is_eligible Genre:Rock;then exit 1;fi
CandidateAlbum='Test Album'
selector_is_eligible Genre:Rock
CandidateAlbum='Test Album [Live]'
printf '%s@@@/music/other.mp3@Genre:Rock@Other Artist@#%s\n' "$((now-3600))" "$CandidateAlbum" > "$ConfigLogFile2"
selector_is_eligible Genre:Rock
ALBUM_MINS=0
printf '%s@@@/music/candidate.mp3@Genre:Rock@Test Artist@#Test Album\n' "$now" > "$ConfigLogFile2"
if selector_is_eligible Genre:Rock;then exit 1;fi
CandidateGenre=Classical
if selector_is_eligible Genre:Rock;then exit 1;fi
printf '%s@@@/music/candidate.mp3.backup@Genre:Rock@Test Artist@#Test Album\n' "$now" > "$ConfigLogFile2"
selector_is_eligible Genre:Rock
CandidateGenre=Rock
ARTIST_MINS=30
CandidateArtist='Test Artist [Live]'
printf '%s@@@/music/other.mp3@Genre:Rock@%s@#Other Album\n' "$now" "$CandidateArtist" > "$ConfigLogFile2"
if selector_is_eligible Genre:Rock;then exit 1;fi
''')

    def test_generic_album_artists_skip_only_artist_cooldown(self):
        self.run_bash(r'''
now=$(date +%s)
ARTIST_MINS=30
ALBUM_MINS=30
for CandidateArtist in 'Various Artists' 'vArIoUs ArTiStS' Soundtrack SCORE;do
    printf '%s@@@/music/other.mp3@Genre:Rock@%s@#Other Album\n' "$now" "$CandidateArtist" > "$ConfigLogFile2"
    selector_is_eligible Genre:Rock
    # Albums still have a cooldown, even with a generic album artist.
    printf '%s@@@/music/other.mp3@Genre:Rock@%s@#Test Album\n' "$now" "$CandidateArtist" > "$ConfigLogFile2"
    if selector_is_eligible Genre:Rock;then exit 1;fi
    # The same track remains blocked regardless of its album.
    printf '%s@@@/music/candidate.mp3@Genre:Rock@%s@#Other Album\n' "$now" "$CandidateArtist" > "$ConfigLogFile2"
    if selector_is_eligible Genre:Rock;then exit 1;fi
done
# Match complete placeholder names; preserve cooldowns for ordinary artists.
for CandidateArtist in 'Real Artist' 'Various Artists Ensemble' 'Score Keeper' 'Soundtrack Orchestra';do
    printf '%s@@@/music/other.mp3@Genre:Rock@%s@#Other Album\n' "$now" "$CandidateArtist" > "$ConfigLogFile2"
    if selector_is_eligible Genre:Rock;then exit 1;fi
done
# Explicit station exclusions remain authoritative.
CandidateArtist='Various Artists'
: > "$ConfigLogFile2"
printf 'AlbumArtist:Various Artists=0\n' > "$InstructionFile"
if selector_is_eligible Genre:Rock;then exit 1;fi
''')

    def test_instance_lock_and_pid_cleanup(self):
        with tempfile.TemporaryDirectory(prefix="mpdq-lock-test-") as directory:
            env = {**os.environ, "TEST_DIR": directory}
            script = FUNCTIONS + SETUP + '''
already_running
already_running
echo locked
read -r finish
'''
            with subprocess.Popen(
                ["bash", "-c", script], env=env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ) as process:
                try:
                    self.assertEqual(process.stdout.readline().strip(), "locked")
                    pidfile = Path(directory) / "state/mpdq.pid"
                    self.assertEqual(pidfile.read_text().strip(), str(process.pid))
                    acquire = FUNCTIONS + '''
LOUD=0
StateDir="$TEST_DIR/state"
already_running
'''
                    other = subprocess.run(
                        ["bash", "-c", acquire], env=env,
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(other.returncode, 97, other.stderr)
                    self.assertTrue(pidfile.exists())
                finally:
                    process.terminate()
                    process.communicate(timeout=10)
            self.assertFalse(pidfile.exists())
            pidfile.write_text("999999999\n")
            other = subprocess.run(
                ["bash", "-c", acquire], env=env,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(other.returncode, 0, other.stderr)
            self.assertFalse(pidfile.exists())

    def test_connection_defaults_and_explicit_settings(self):
        self.run_bash(r'''
XDG_CONFIG_HOME="$TEST_DIR/xdg"
printf 'musicinfo=ffprobe\n' > "$ConfigFile"
read_variables
[ "$MPDBASE" == "$HOME/Music" ]
[ "$MPD_HOST" == localhost ]
[ "$MPD_PORT" == 6600 ]
mkdir -p "$XDG_CONFIG_HOME/mpd"
printf '  music_directory "/music with spaces"\n' > "$XDG_CONFIG_HOME/mpd/mpd.conf"
read_variables
[ "$MPDBASE" == '/music with spaces' ]
printf 'musicdir=/explicit music\nmpdserver=remote\nmpdport=6601\nmpdpass=secret\nmusicinfo=ffprobe\n' > "$ConfigFile"
read_variables
[ "$MPDBASE" == '/explicit music' ]
[ "$MPD_HOST" == remote ]
[ "$MPD_PORT" == 6601 ]
[ "$host_arg" == secret@remote ]
printf 'musicdir=\nmpdserver=\nmpdport=\nmusicinfo=ffprobe\n' > "$ConfigFile"
read_variables
[ "$MPDBASE" == '/music with spaces' ]
[ "$MPD_HOST" == localhost ]
[ "$MPD_PORT" == 6600 ]
rm "$ConfigFile"
read_variables
[ "$MPDBASE" == '/music with spaces' ]
[ "$MPD_HOST" == localhost ]
[ "$MPD_PORT" == 6600 ]
''')

    def test_command_line_settings_override_station_settings(self):
        self.run_bash(r'''
ConfigDir="$TEST_DIR/config"
CacheDir="$TEST_DIR/cache"
printf 'Setting:ROTATE_TIME=8\nSetting:NOREPLAY_ROTATE_TIME=9\nSetting:ALBUM_MINS=30\nSetting:ARTIST_MINS=40\n' > "$InstructionFile"
load_instruction_settings
[ "$ROTATE_TIME" == 8 ]
[ "$NOREPLAY_ROTATE_TIME" == 9 ]
[ "$ALBUM_MINS" == 30 ]
[ "$ARTIST_MINS" == 40 ]
read_variables() { :; }
load_choose_genre() { :; }
mpc() { echo 'volume: 100% repeat: off random: off consume: on'; }
main() {
    [ "$ROTATE_TIME" == 2 ]
    [ "$NOREPLAY_ROTATE_TIME" == 3 ]
    [ "$ALBUM_MINS" == 90 ]
    [ "$ARTIST_MINS" == 91 ]
}
set -- --rotate 2 --noreplay 3 --album-mins 90 --artist-mins 91
''' + ARGUMENTS)

    def test_metadata_tool_detection(self):
        self.run_bash(r'''
XDG_CONFIG_HOME="$TEST_DIR/xdg"
: > "$ConfigFile"
command() {
    if [ "$1" == -v ];then
        case " $AvailableTools " in
            *" $2 "*) echo "/fake/$2" ;;
            *) return 1 ;;
        esac
    else
        builtin command "$@"
    fi
}
AvailableTools='ffprobe exiftool eyeD3'
read_variables
[ "$MUSICINFO" == ffprobe ]
AvailableTools='exiftool eyeD3'
read_variables
[ "$MUSICINFO" == exiftool ]
AvailableTools=eyeD3
read_variables
[ "$MUSICINFO" == eyeD3 ]
AvailableTools=mp3info
read_variables
[ "$MUSICINFO" == '' ]
AvailableTools=''
read_variables
[ "$MUSICINFO" == '' ]
printf 'musicinfo=exiftool\n' > "$ConfigFile"
AvailableTools=ffprobe
read_variables
[ "$MUSICINFO" == exiftool ]
ConfigDir="$TEST_DIR/config"
LOUD=1
output=$(change_station missing)
[ "$output" == '[ERROR] missing not found!' ]
''')


if __name__ == "__main__":
    unittest.main()
