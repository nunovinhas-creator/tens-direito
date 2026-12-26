"""Vídeo da PSU (`prestacao-social-unica.html#video`) e o cartão da página inicial."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PAGINA = (RAIZ / "prestacao-social-unica.html").read_text(encoding="utf-8")
SECCAO = re.search(r'<section class="video-psu" id="video".*?</section>', PAGINA, re.S).group(0)


def test_so_carrega_quando_a_pessoa_toca():
    assert 'preload="none"' in SECCAO and "autoplay" not in SECCAO


def test_ficheiros_existem_e_sao_leves():
    video = RAIZ / "assets/video/psu-explicada.mp4"
    assert video.stat().st_size < 6_000_000
    assert (RAIZ / "assets/img/psu-video.webp").exists()


def test_tem_o_texto_escrito_e_sem_valores_em_euros():
    """O vídeo não se atualiza sozinho: um valor lá dentro ficava errado com o IAS novo."""
    assert "Ler o texto do vídeo" in SECCAO and "1 de janeiro de 2027" in SECCAO
    assert "€" not in SECCAO


def test_evento_so_com_a_etapa_e_com_guarda():
    script = PAGINA[PAGINA.index("getElementById('video-psu-leitor')"):]
    assert "if (typeof gtag === 'function') gtag('event', 'video_psu', { etapa: etapa });" in script


def test_cartao_da_pagina_inicial_aponta_para_o_video():
    inicio = (RAIZ / "index.html").read_text(encoding="utf-8")
    assert '<a href="/prestacao-social-unica.html#video" class="video-cartao">' in inicio
    assert "<video" not in inicio
