import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SOURCE = (Path(__file__).resolve().parents[1] / "mpdq").read_text()
FUNCTIONS = SOURCE[SOURCE.index("function loud()"):SOURCE.index("# Wherein we parse arguments")]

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
                echo '3:00§Test Album§Test Artist§Rock'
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


if __name__ == "__main__":
    unittest.main()
