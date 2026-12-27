"""Character pictures come from Blizzard's own site, over a secure connection."""
import unittest

from forever_app.online import armory

PAGE = '{"render":{"foreground":{"url":"%s"}}}'


class PictureAddressTests(unittest.TestCase):
    def test_only_blizzards_addresses_are_used(self):
        good = "https://render.worldofwarcraft.com/forever-us/character/1-main-raw.png"
        self.assertEqual(armory.picture_url(PAGE % good), good)
        self.assertEqual(armory.picture_url(PAGE % good.replace("https:", "http:")), good)
        for bad in ("https://example.org/1.png", "https://worldofwarcraft.com.example.org/1.png"):
            self.assertIsNone(armory.picture_url(PAGE % bad))
