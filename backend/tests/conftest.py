import os
import tempfile

os.environ["HOME"] = tempfile.mkdtemp(prefix="openui-test-")
os.environ.setdefault("OPENAI_API_KEY", "unused")
