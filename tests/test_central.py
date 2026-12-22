"""Transcrição e imagem seguem o painel (Nei, 22/12/2026: "leva tudo para o painel")."""
import pytest
from otv.provedores import imagem, transcricao

@pytest.fixture(autouse=True)
def _central(tmp_path, monkeypatch):
    (tmp_path / "m.env").write_text(""); monkeypatch.setenv("INEMA_MODELOS_ENV", str(tmp_path / "m.env"))

def test_sem_modelos_env_fica_como_antes(monkeypatch):
    monkeypatch.setenv("INEMA_MODELOS_ENV", "/nao/existe")
    monkeypatch.setattr(transcricao, "transcrever_groq", lambda a: "groq")
    assert transcricao.PROVEDORES["central"]("a", {}) == "groq" and isinstance(imagem.criar_imagem({}), imagem.Fal)

VOX = '''import json, os, sys
if os.environ.get("FALHA"): print("[error] sem reserva definida"); sys.exit(1)
print("[transcription] motor groq · m1")
o = sys.argv[sys.argv.index("--outdir") + 1]; os.makedirs(o)
json.dump([{"start": 0, "end": 1.2, "text": "oi", "words": [{"word": "oi", "start": 0, "end": 1}]}], open(o + "/transcript.json", "w"))
'''

def test_transcricao_central(tmp_path, monkeypatch):
    (tmp_path / "transcrever_v1.py").write_text(VOX); monkeypatch.setenv("INEMAVOX_DIR", str(tmp_path))
    t = transcricao.PROVEDORES["central"](tmp_path / "a.opus", {})
    assert t["provedor"] == "groq/m1" and t["palavras"][0]["t"] == "oi" and t["fins_segmento"] == [1.2]
    monkeypatch.setenv("FALHA", "1")
    with pytest.raises(RuntimeError, match="sem reserva"): transcricao.transcrever_central(tmp_path / "a.opus")

def test_sem_inemavox_explica(tmp_path, monkeypatch):
    monkeypatch.setenv("INEMAVOX_DIR", str(tmp_path))
    with pytest.raises(RuntimeError, match="--provedor groq"): transcricao.transcrever_central("a.opus")

PNG = "python3 -c 'import sys;sys.stdout.buffer.write(b\"\\x89PNG\" + b\"%s\" * 2000)'"

def _cmds(tmp_path, monkeypatch, codex, reserva):
    import subprocess
    real = subprocess.run
    c, r = tmp_path / "codex.sh", tmp_path / "reserva.sh"
    c.write_text("#!/bin/sh\n" + codex); r.write_text("#!/bin/sh\n" + reserva); c.chmod(0o755); r.chmod(0o755)
    monkeypatch.setenv("INEMA_IMAGEM_CMD", str(r))
    monkeypatch.setattr(imagem.subprocess, "run", lambda a, **k: real([str(c)] if a[0] == "codex" else a, **k))

def test_imagem_codex_e_reserva(tmp_path, monkeypatch):
    out = tmp_path / "x/seg.png"
    _cmds(tmp_path, monkeypatch, PNG % "a" + " > arte.png", "exit 9")
    assert imagem.criar_imagem({}).gerar("p", out)["provedor"] == "codex/image_gen"
    _cmds(tmp_path, monkeypatch, "exit 1", PNG % "r" + ' > "$2"')
    assert imagem.criar_imagem({}).gerar("p", out)["provedor"] == "reserva do painel" and out.read_bytes()[-1:] == b"r"
    _cmds(tmp_path, monkeypatch, ": > arte.png", "exit 4")      # arquivo vazio não é imagem
    with pytest.raises(RuntimeError): imagem.criar_imagem({}).gerar("p", tmp_path / "z.png")
    assert not (tmp_path / "z.png").exists()
    _cmds(tmp_path, monkeypatch, "exit 1", "echo nenhuma reserva >&2; exit 4")
    with pytest.raises(RuntimeError, match="nenhuma reserva"): imagem.criar_imagem({}).gerar("p", tmp_path / "y.png")
