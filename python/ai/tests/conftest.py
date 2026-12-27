from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "original_files"
LIB = ROOT / "cpp" / "simulator" / ("origamo_sim_native.dll" if __import__('sys').platform == 'win32' else "liborigamo_sim_native.so")
@pytest.fixture
def data_dir(): return DATA
@pytest.fixture
def library_path(): return LIB
