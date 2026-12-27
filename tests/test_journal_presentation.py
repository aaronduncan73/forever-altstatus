import tempfile
import unittest
from pathlib import Path

from forever_app.dungeons import journal


class JournalPresentation(unittest.TestCase):
    def test_named_lead_in_and_later_literal_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp, "Data")
            data.mkdir()
            (data / "QuestChains.lua").write_text(
                'FDJ.QUEST_PREREQ_CHAINS = {[14]={{id=12,name="First"}}}\n'
                'FDJ.QUEST_PREREQ_DETAILS = {[12]={pickup="Village"}}\n')
            (data / "QuestUpdates.lua").write_text(
                'FDJ.QUEST_PREREQ_CHAINS[14] = {{id=12,name="First"},{id=13,name="Second",breadcrumb=true}}\n')
            j = journal.Journal(tmp)
            self.assertEqual([step["id"] for step in j.lead_in(14)], [12, 13])
            self.assertEqual(j.lead_in(14)[0]["pickup"], "Village")
            self.assertTrue(j.lead_in(14)[1]["breadcrumb"])
            self.assertEqual(j.lead_in(999), [])

    def test_literal_details_survive_a_reference_to_the_separate_start_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp, "Data")
            data.mkdir()
            (data / "QuestUpdates.lua").write_text(
                'FDJ.QUEST_PREREQ_CHAINS[9] = {{id=7,name="Find the scout"}}\n'
                'FDJ.QUEST_PREREQ_DETAILS[7] = {\n'
                '    pickup = "Camp",\n'
                '    map = FDJ.QUEST_START_MAPS and FDJ.QUEST_START_MAPS[7],\n'
                '    turnin = "Scout",\n}\n')
            step, = journal.Journal(tmp).lead_in(9)
            self.assertEqual((step["pickup"], step["turnin"]), ("Camp", "Scout"))
            self.assertNotIn("map", step)

    def test_portrait_uses_display_id_and_missing_art(self):
        with tempfile.TemporaryDirectory() as tmp:
            j = journal.Journal(tmp)
            j.displays = {639: 2029}
            folder = Path(tmp, "Media", "Portraits")
            folder.mkdir(parents=True)
            face = folder / "2029.tga"
            face.touch()
            self.assertEqual(Path(j.portrait_path({"npc": 639})), face)
            self.assertIsNone(j.portrait_path({"npc": 2029}))
            self.assertIsNone(j.portrait_path({"customIcon": "Interface\\Icons\\Generic"}))
