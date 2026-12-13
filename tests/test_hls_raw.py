import unittest

from app.hls_raw import Segment, _attrs, _resolve


class HlsRawHelpersTest(unittest.TestCase):
    def test_resolve_relative_segment_and_preserve_same_host_token(self):
        playlist = "https://cdn.example/live/index.m3u8?token=abc"
        self.assertEqual(
            _resolve(playlist, "segment001.ts"),
            "https://cdn.example/live/segment001.ts?token=abc",
        )

    def test_resolve_absolute_cross_host_url_without_copying_token(self):
        playlist = "https://cdn.example/live/index.m3u8?token=abc"
        target = "https://media.example/segment.ts"
        self.assertEqual(_resolve(playlist, target), target)

    def test_parse_hls_attribute_list(self):
        self.assertEqual(
            _attrs('BANDWIDTH=2500000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"'),
            {
                "BANDWIDTH": "2500000",
                "RESOLUTION": "1920x1080",
                "CODECS": "avc1.640028,mp4a.40.2",
            },
        )

    def test_segment_defaults(self):
        segment = Segment(seq=12, url="https://cdn.example/12.ts", duration=6.0)
        self.assertEqual(segment.seq, 12)
        self.assertEqual(segment.key_method, "NONE")
        self.assertFalse(segment.discontinuity)


if __name__ == "__main__":
    unittest.main()
