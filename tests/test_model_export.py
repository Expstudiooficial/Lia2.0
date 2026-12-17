import importlib.util
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from lia.prism import image_turn


@unittest.skipUnless(importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy"), "images extra")
class ModelExportTest(unittest.TestCase):
    @patch("lia.model_export.shutil.which",return_value=None)
    def test_portable_export_and_flat_scene(self, _):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,LIA_IMAGE_DIR=folder):
            text, _ = image_turn("/image 3d bunny waving seed 22",None,None)
            model, = Path(folder).glob("*.glb")
            self.assertIn(model.as_uri(),text)
            self.assertNotIn(".blend",text)
            data = model.read_bytes()
            magic, version, size, length, kind = struct.unpack_from("<4sIII4s",data)
            self.assertEqual((magic,version,size,kind),(b"glTF",2,len(data),b"JSON"))
            doc = json.loads(data[20:20+length])
            self.assertGreater(len(doc["meshes"]),20)
            self.assertEqual(len(doc["nodes"][0]["children"]),len(doc["meshes"]))
            self.assertGreater(len(doc["materials"]),3)
            self.assertEqual(len(data)-28-length,doc["buffers"][0]["byteLength"])
            text, _ = image_turn("/image ocean seed 22",None,None)
            self.assertNotIn(".glb",text)
            self.assertEqual(list(Path(folder).glob("*.glb")),[model])
