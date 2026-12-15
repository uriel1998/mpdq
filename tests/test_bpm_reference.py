"""Exercise selection against a mock MPD without connecting to a live server."""
import pathlib
import re
import subprocess
import tempfile
import unittest

SOURCE = pathlib.Path(__file__).resolve().parents[1] / 'mpdq'
FUNCTIONS = '\n'.join(re.findall(r'^function .*?^}', SOURCE.read_text(), re.M | re.S))

SETUP = r'''
source "$1"
ConfigFile="$2/settings"
ConfigLogFile="$2/history"
ConfigLogFile2="$2/history"
InstructionFile="$2/station"
MPDBASE=/mock
REMOTE=1
SONGLENGTH=15
BPM_REFERENCE=120
BPM_SPREAD=20
BPM_RANGE=1
CurrentSongBpm=120
QUEUE_TIME_OFFSET=0
ARTIST_MINS=0
ALBUM_MINS=0
EMERGENCY_ROTATE=0
TRACKS=$'near\nfar\nunknown'
loud() { :; }
count_selector_plays() { TimesPlayed=0; }
selector_weight_from_name() { CurrWeight=10; }
resolve_selector_query_value() { ResolvedSelectorValue="$2"; }
get_song_bpm() {
    case "$1" in
        near) SongBpm=120;;
        far) SongBpm=400;;
        *) SongBpm="";;
    esac
}
mpc() {
    while [[ "$1" == --* ]];do shift 2;done
    case "$1:$2" in
        find:genre) printf '%s\n' "$TRACKS";;
        find:filename) printf '1:00§album-%s§artist-%s§Rock\n' "$3" "$3";;
        *) echo 'Unexpected MPD call' >&2; return 1;;
    esac
}
'''


class ReferenceBpmTests(unittest.TestCase):
    def run_shell(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / 'functions').write_text(FUNCTIONS)
            (root / 'settings').write_text('genres_exclude_album_check=Rock\n')
            (root / 'history').write_text('')
            (root / 'station').write_text('')
            result = subprocess.run(
                ['bash', '-c', SETUP + '\n' + body, 'test',
                 str(root / 'functions'), tmp],
                text=True, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout.strip()

    def test_preference_curve_is_symmetric_and_never_zero(self):
        self.assertEqual(self.run_shell('''
for SongBpm in 120 100 140 80 160 999 '';do
    reference_bpm_weight
    echo "$BpmWeight"
done
''').splitlines(), ['10000', '5000', '5000', '2000', '2000', '5', '5000'])

    def test_far_and_unknown_tracks_can_fill_sparse_pool(self):
        self.assertEqual(self.run_shell('''
for TRACKS in far unknown;do
    selector_is_eligible Genre:Rock || exit 1
    echo "$EligibleSongStem"
done
''').splitlines(), ['far', 'unknown'])

    def test_target_is_preferred_but_distant_track_can_win(self):
        near_count, far_count = map(int, self.run_shell('''
TRACKS=$'near\nfar'
# A broad spread makes both results frequent enough for a stable smoke test.
BPM_SPREAD=140
RANDOM=1234
near_count=0
far_count=0
for ((n=0; n<100; n++));do
    selector_is_eligible Genre:Rock || exit 1
    case "$EligibleSongStem" in
        near) ((near_count+=1));;
        far) ((far_count+=1));;
        *) exit 1;;
    esac
done
echo "$near_count $far_count"
''').split())
        self.assertGreater(near_count, 55)
        self.assertGreater(far_count, 0)

    def test_repeat_checks_still_exclude_track_at_reference(self):
        self.assertEqual(self.run_shell('''
printf '9999999999@@@/mock/near@Genre:Rock@artist-near@#album-near\n' > "$ConfigLogFile2"
TRACKS=$'near\nfar'
selector_is_eligible Genre:Rock || exit 1
echo "picked:$EligibleSongStem:$EligibleSongFile:$EligibleAlbum:$EligibleArtist:$EligibleGenre:$EligibleLength"
''').splitlines()[-1], 'picked:far:/mock/far:album-far:artist-far:Rock:60')

    def test_explicit_exclusions_still_apply(self):
        self.assertEqual(self.run_shell('''
echo 'Album:album-near=0' > "$InstructionFile"
TRACKS=$'near\nfar'
selector_is_eligible Genre:Rock || exit 1
echo "$EligibleSongStem"
'''), 'far')

    def test_disabled_reference_preserves_hard_gate(self):
        self.assertEqual(self.run_shell('''
BPM_REFERENCE=0
TRACKS=far
if selector_is_eligible Genre:Rock;then exit 1;fi
TRACKS=near
selector_is_eligible Genre:Rock || exit 1
echo "$EligibleSongStem"
'''), 'near')

    def test_station_settings_load(self):
        self.assertEqual(self.run_shell('''
printf 'Setting:BPM_REFERENCE=130\nSetting:BPM_SPREAD=35\n' > "$InstructionFile"
load_instruction_settings
echo "$BPM_REFERENCE $BPM_SPREAD"
'''), '130 35')


if __name__ == '__main__':
    unittest.main()
