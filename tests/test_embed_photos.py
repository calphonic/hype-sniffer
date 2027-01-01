import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.abspath(os.environ.get("SKILL_DIR") or os.path.join(HERE, "..", "hype-sniffer"))
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
import embed_photos  # noqa: E402

CARD = ('<article class="card"><a class="photo" href="%s" target="_blank" rel="noopener">View photo</a>'
        '<h3>Model %s</h3></article>')


class EmbedPhotos(unittest.TestCase):
    def test_pictures_are_built_in_and_failures_stay_links(self):
        page = CARD % ("https://a.example/1.jpg?x=1&amp;y=2", "One") + CARD % ("https://a.example/2.jpg", "Two")
        asked = []

        def get(url):
            asked.append(url)
            return b"\xff\xd8\xffdata" if "1.jpg" in url else b"<html>blocked</html>"

        out, results = embed_photos.embed(page, get)
        self.assertEqual(asked[0], "https://a.example/1.jpg?x=1&y=2")
        self.assertEqual(out.count("<img"), 1)
        self.assertIn('alt="Model One" src="data:image/jpeg;base64,', out)
        self.assertIn('href="https://a.example/2.jpg" target="_blank" rel="noopener">View photo</a>', out)
        self.assertEqual([problem for _, problem in results], [None, "not a picture"])

    def test_only_public_https_addresses(self):
        for url in ("http://example.com/a.jpg", "file:///etc/passwd", "https://127.0.0.1/a.jpg",
                    "https://10.0.0.5/a.jpg"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    embed_photos.public(url)


if __name__ == "__main__":
    unittest.main()
