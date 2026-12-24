from __future__ import annotations

import pytest

import local_model


def test_only_the_text_part_is_used(tmp_path):
    text, picture = tmp_path / "text", tmp_path / "picture"
    text.write_bytes(b"x" * 100)
    picture.write_bytes(b"x" * 10)
    shown = f"# made by Ollama\nFROM {picture}\nFROM {text}\nTEMPLATE {{{{ .Prompt }}}}\nPARSER p\n"
    recipe = local_model.modelfile(shown + "PARAMETER top_k 20\nLICENSE FROM here")
    assert recipe.startswith(f'FROM "{text}"\nTEMPLATE') and str(picture) not in recipe
    assert "PARAMETER num_gpu 0" in recipe and "top_k" not in recipe


def test_everything_stays_in_the_project_folder():
    for name in ("OLLAMA_MODELS", "TMP", "TEMP"):
        assert local_model.SETTINGS[name].startswith(str(local_model.ROOT))
    assert local_model.SETTINGS["OLLAMA_HOST"].startswith("127.0.0.1:")


def test_the_model_does_not_start_without_enough_memory():
    with pytest.raises(SystemExit, match=r"1\.7 GB"):
        local_model.check_memory(1.7)
    local_model.check_memory(8.0)
    local_model.check_memory(None)  # not known on this system
