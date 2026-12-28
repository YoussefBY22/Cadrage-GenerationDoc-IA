"""Gabarit Ollama de référence par modèle de base : qwen3:8b n'a pas le même gabarit que qwen3:4b."""

import pytest

from training import export_gguf as e


def test_gabarits_4b_et_8b_differents_memes_parametres():
    g4, g8 = e.base_modelfile_text("qwen3:4b"), e.base_modelfile_text("qwen3:8b")
    assert not e.same_template(g4, g8)  # le 8b gère /think et /no_think
    params = lambda m: sorted(x for x in e.template_body(m).splitlines() if x.startswith("PARAMETER "))
    assert params(g4) == params(g8)
    assert "/no_think" in g8 and "/no_think" not in g4


def test_modelfile_exporte_suit_le_modele_de_base():
    m8 = e.modelfile_text(e.base_modelfile_text("qwen3:8b"), "model.gguf", "Apache-2.0 (qwen3:8b)")
    assert m8.startswith("FROM ./model.gguf") and "/no_think" in m8 and 'LICENSE "Apache-2.0 (qwen3:8b)"' in m8


def test_gabarit_inconnu_refuse():
    with pytest.raises(e.ExportError):
        e.base_modelfile_text("qwen3:32b")


def test_invite_8b_relevee_sur_ollama():
    from training.train_lora import render_prompt
    assert render_prompt("SYS", "USR", "qwen3:8b") == (
        "<|im_start|>system\n\nSYS<|im_end|>\n<|im_start|>user\nUSR /no_think<|im_end|>\n"
        "<|im_start|>assistant\n<think>\n\n</think>\n\n")
    assert render_prompt("SYS", "USR") == render_prompt("SYS", "USR", "qwen3:4b")  # 4b inchangé
    with pytest.raises(ValueError):
        render_prompt("SYS", "USR", "qwen3:32b")
