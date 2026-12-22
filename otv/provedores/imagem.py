"""Provedor de imagem (Task 10b) — gera a ilustração que substitui o apresentador.

O padrão é `central`: quem o painel escolher (card exb, Recursos), hoje o Codex image_gen pela
assinatura, com a reserva definida em INEMA_IMAGEM_RESERVA. `fal` (flux-2-klein, API paga) só se pedido. O contrato é mínimo de propósito — `gerar(prompt, destino) -> uso` —
porque a fase `substituir` só precisa de "um PNG 16:9 neste caminho"; trocar de
provedor é escrever outra classe com esse mesmo método.
"""
import os, subprocess, tempfile
import requests
from pathlib import Path
from otv.util.keys import key
from otv.provedores.transcricao import modelos_env

FAL_MODELO = "fal-ai/flux-2/klein/9b"


class Imagem:
    nome = "?"

    def gerar(self, prompt, destino):  # -> uso (dict)
        raise NotImplementedError


class Fal(Imagem):
    def __init__(self, modelo=FAL_MODELO):
        self.modelo, self.nome = modelo, f"fal/{modelo}"

    def gerar(self, prompt, destino):
        r = requests.post(f"https://fal.run/{self.modelo}",
                          headers={"Authorization": f"Key {key('FAL_KEY')}"},
                          json={"prompt": prompt, "image_size": "landscape_16_9",
                                "num_images": 1, "output_format": "png"},
                          timeout=300)
        r.raise_for_status()
        j = r.json()
        imgs = j.get("images") or []
        if not imgs or not imgs[0].get("url"):
            raise RuntimeError(f"fal não devolveu imagem: {str(j)[:200]}")
        # download atômico: um .parte renomeado no fim, pra que um PNG truncado por
        # queda de rede nunca seja reaproveitado como "já gerado" na próxima rodada.
        destino = Path(destino); destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(destino.suffix + ".parte")
        img = requests.get(imgs[0]["url"], timeout=300)
        img.raise_for_status()
        tmp.write_bytes(img.content); tmp.replace(destino)
        return {"provedor": self.nome, "cost": 0.0}


def _png(arq):
    """Imagem de verdade: arquivo vazio ou pela metade não conta como pronto."""
    return arq.exists() and arq.stat().st_size > 1000 and arq.read_bytes()[:4] == b"\x89PNG"


class Central(Imagem):
    """Codex image_gen; se falhar, a reserva definida no painel, pelo inema-imagem. Reserva vazia = para e avisa."""
    nome = "codex"

    def gerar(self, prompt, destino):
        destino = Path(destino); destino.parent.mkdir(parents=True, exist_ok=True)
        cmd = Path(os.environ.get("INEMA_IMAGEM_CMD") or Path.home() / "projetos/wifi/scripts/inema-imagem")
        env = {**os.environ, "PATH": f"{Path.home()}/.npm-global/bin:{os.environ.get('PATH', '')}"}
        with tempfile.TemporaryDirectory() as d:
            arte, quem = Path(d) / "arte.png", "codex/image_gen"
            try:
                r = subprocess.run(["codex", "exec", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox", "-"],
                                   input="Use a ferramenta de geração de imagem (image_gen) para criar UMA imagem horizontal 16:9, sem nenhum "
                                         "texto. Salve como ./arte.png neste diretório e responda só 'ok'.\n\nImagem: " + prompt,
                                   cwd=d, env=env, capture_output=True, text=True, timeout=1500)
                erro = (r.stderr or r.stdout)[-200:].strip()
            except (subprocess.TimeoutExpired, OSError) as e:
                erro = str(e)[:200]
            if not _png(arte):
                if not cmd.exists():
                    raise RuntimeError(f"o Codex não gerou a imagem ({erro}) e não há reserva")
                r = subprocess.run([str(cmd), "-o", str(arte), "--formato", "16x9", "--pronto"], input=prompt, capture_output=True, text=True)
                if r.returncode or not _png(arte):
                    raise RuntimeError(f"o Codex não gerou a imagem ({erro}); {(r.stderr or r.stdout).strip()[-250:]}")
                quem = "reserva do painel"
            tmp = destino.with_suffix(destino.suffix + ".parte")
            tmp.write_bytes(arte.read_bytes()); tmp.replace(destino)
        self.nome = quem
        return {"provedor": quem, "cost": 0.0}


def criar_imagem(cfg, slot=None):
    slot = slot or cfg.get("imagem", "central")
    if slot == "central" and not modelos_env().exists():
        slot = "fal"   # máquina sem o arquivo central (VPS, clone novo): como sempre foi
    if slot == "central":
        return Central()
    if slot == "fal":
        return Fal(cfg.get("modelos", {}).get("fal_imagem", FAL_MODELO))
    raise ValueError(f"provedor de imagem desconhecido: {slot!r} (use 'central' ou 'fal')")
