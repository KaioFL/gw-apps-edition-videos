"""GW Apps Edition Videos — slideshow: fotos paradas com texto, em vídeo e em imagens para carrossel.

Cada slideshow é uma pasta de vídeo comum com um arquivo slideshow.json e a pasta "fotos".
O vídeo pronto vai para _Prontos, igual aos outros; as imagens prontas ficam na pasta "carrossel".

Uso pela linha de comando (sem abrir o painel):
    python slideshow.py <pasta-do-slideshow> <saida.mp4>
"""
import os
import re
import sys
import json
import functools

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import editor   # noqa: E402
import trilhas  # noqa: E402

ARQ = "slideshow.json"
FOTOS, CARROSSEL = "fotos", "carrossel"
EXT_FOTO = (".jpg", ".jpeg", ".png", ".webp")
W, H, FPS = 1080, 1920, 30
MAX_SLIDES = 35

FONTE_PADRAO = "Arial Bold"
ARIAL = (r"C:\Windows\Fonts\arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
ESTILOS = {"contorno": "Branco com contorno", "sombra": "Branco com sombra", "caixa": "Caixinha branca", "faixa": "Faixa preta"}
# estilos do Banco de Copies ("w" saiu com contorno nos vídeos de referência)
ESTILO_DO_BANCO = {"w": "contorno", "box": "caixa", "band": "faixa"}
TIPOS = {"avatar": "Pessoa", "objeto": "Objeto ou lugar", "app": "Celular com o app"}
SOM_PADRAO = "@lofi"      # trilha calma, de fundo; projetos antigos com "@sala" (era um chiado) caem nela

PADRAO = {"estilo": "contorno", "fonte": FONTE_PADRAO, "tamanho": 62, "segundos": 4.2, "musica": SOM_PADRAO, "volume": -24,
          "slides": [], "legenda_post": "", "codigo": "", "insta": None, "apoio": None}
# visuais prontos: título, segunda linha e estilo que combinam entre si
VISUAIS = {
    "Montserrat": {"estilo": "contorno", "fonte": "Montserrat ExtraBold", "tamanho": 62, "apoio": {"fonte": "Montserrat ExtraBold", "tamanho": 47}},
    "Poppins": {"estilo": "contorno", "fonte": "Poppins Bold", "tamanho": 68, "apoio": {"fonte": "Poppins Medium", "tamanho": 48}},
    "Limpo, com caixa branca": {"estilo": "caixa", "fonte": "Inter", "tamanho": 58, "apoio": {"fonte": "Inter", "tamanho": 46}},
    "Elegante, itálico": {"estilo": "sombra", "fonte": "DM Serif (itálica)", "tamanho": 86, "apoio": {"fonte": "Poppins Medium", "tamanho": 47}},
    "Impacto": {"estilo": "contorno", "fonte": "Anton", "tamanho": 86, "apoio": {"fonte": "Poppins Medium", "tamanho": 48}},
}
SLIDE = {"foto": "", "tipo": "", "texto": "", "caixa": "", "y": None, "tamanho": None, "segundos": None,
         "print": "", "tela": None, "prompt": "", "qual_print": ""}


# =================================================================== arquivo do slideshow
def _num(v, menor, maior, padrao=None):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return padrao
    return max(menor, min(maior, v)) if v == v else padrao


def _foto_ok(n):
    n = str(n or "")
    return n if n and n == os.path.basename(n) and "/" not in n and "\\" not in n and n.lower().endswith(EXT_FOTO) else ""


def _tela_ok(t):
    try:
        q = [[float(x), float(y)] for x, y in t]
    except (TypeError, ValueError):
        return None
    return q if len(q) == 4 and all(-0.5 <= v <= 1.5 for p in q for v in p) else None


def normalizar(d):
    """Confere tudo o que vem do painel ou do arquivo: só passam campos conhecidos e nos limites."""
    d = d if isinstance(d, dict) else {}
    r = dict(PADRAO)
    r["estilo"] = d.get("estilo") if d.get("estilo") in ESTILOS else PADRAO["estilo"]
    r["fonte"] = d.get("fonte") if d.get("fonte") in fontes() else FONTE_PADRAO
    r["tamanho"] = _num(d.get("tamanho"), 24, 140, PADRAO["tamanho"])
    r["segundos"] = _num(d.get("segundos"), 0.5, 20, PADRAO["segundos"])
    r["volume"] = _num(d.get("volume"), -40, -8, PADRAO["volume"])
    r["musica"] = str(d.get("musica") or SOM_PADRAO)[:200]
    if r["musica"] == "@sala":
        r["musica"], r["volume"] = SOM_PADRAO, PADRAO["volume"]
    r["legenda_post"] = str(d.get("legenda_post") or "")[:2200]
    r["codigo"] = str(d.get("codigo") or "")[:20]
    r["insta"] = musica_insta(d.get("insta"))
    ap = d.get("apoio") if isinstance(d.get("apoio"), dict) else {}      # segunda linha em outra fonte, menor: título e apoio
    r["apoio"] = {"fonte": ap["fonte"], "tamanho": _num(ap.get("tamanho"), 24, 140, 50)} if ap.get("fonte") in fontes() else None
    r["slides"] = []
    for s in (d.get("slides") or [])[:MAX_SLIDES]:
        if not isinstance(s, dict):
            continue
        r["slides"].append({
            "foto": _foto_ok(s.get("foto")), "tipo": s.get("tipo") if s.get("tipo") in TIPOS else "",
            "texto": str(s.get("texto") or "")[:900], "caixa": str(s.get("caixa") or "")[:400],
            "y": _num(s.get("y"), 3, 97), "tamanho": _num(s.get("tamanho"), 24, 140), "segundos": _num(s.get("segundos"), 0.5, 20),
            "print": _foto_ok(s.get("print")), "tela": _tela_ok(s.get("tela")),
            "prompt": str(s.get("prompt") or "")[:4000], "qual_print": str(s.get("qual_print") or "")[:300]})
    return r


# =================================================================== músicas do Instagram
# O programa não baixa nem grava música de artista: guarda só qual é e em que ponto começa. Aqui ela toca pelo player do YouTube,
# e no post entra a do próprio Instagram, que é a que conta como música em alta.
ARQ_INSTA = "musicas_do_instagram.json"
INSTA_PADRAO = [
    ["B402rKl4bUg", "the cure", "Olivia Rodrigo", 225, "balada emocional que vai crescendo"],
    ["l08Zw-RY__Q", "WILDFLOWER", "Billie Eilish", 139, "balada lenta, voz suave"],
    ["d5gf9dXbPi0", "BIRDS OF A FEATHER", "Billie Eilish", 38, "doce e muito conhecida"],
    ["UdRAXWNvjzE", "we can't be friends", "Ariana Grande", 121, "pop melancólico"],
    ["82-jTNka3uc", "hate that i made you love me", "Ariana Grande", 67, "pop melancólico, de 2026"],
    ["NmGGDYyJ8tU", "begged", "Olivia Rodrigo", 57, "balada"],
    ["ngyaXb9BohU", "stupid song", "Olivia Rodrigo", 171, "balada"],
    ["SOxmA-nKfbU", "ceilings", "Lizzy McAlpine", 133, "calma, famosa em vídeo de fotos"],
    ["fOQ_-gZsnYQ", "back to friends", "sombr", 134, "voz masculina, melancólica"],
    ["xy3AcmW0lrQ", "End of Beginning", "Djo", 33, "voz masculina, nostálgica"],
    ["otzXtiodkEE", "Die On This Hill", "SIENNA SPIRO", 159, "balada forte"],
    ["_e2zsZGYQ_g", "The End Of The World", "SIENNA SPIRO", 102, "do filme Vingadores: Doutor Destino"],
    ["MiAoetOXKcY", "Say Yes To Heaven", "Lana Del Rey", 32, "lenta e sonhadora"],
    ["zDOILKOOUCo", "Iris", "Goo Goo Dolls", 15, "clássico"],
    ["yKNxeF4KMsY", "Yellow", "Coldplay", 88, "clássico"],
    ["2PRvp-mP_q0", "drivers license", "Olivia Rodrigo", 143, "balada, primeiro sucesso dela"],
    ["ZQFmRXgeR-s", "happier", "Olivia Rodrigo", 88, "balada calma"],
    ["AyX_LL9nWSE", "favorite crime", "Olivia Rodrigo", 93, "balada, muito usada em edições"],
    ["dpnTd9Dx2OM", "What Was I Made For?", "Billie Eilish", 114, "a original, cantada"],
    ["b6WNdcZpDhQ", "when the party's over", "Billie Eilish", 39, "lenta, voz suave"],
    ["d--DyK0wtYo", "ocean eyes", "Billie Eilish", 137, "doce e sonhadora"],
    ["EMuUlWqKyDU", "I Love You, I'm Sorry", "Gracie Abrams", 89, "pop calmo, voz feminina"],
    ["zLSUp53y-HQ", "cardigan", "Taylor Swift", 123, "nostálgica"],
    ["nn_0zPAfyo8", "august", "Taylor Swift", 104, "nostálgica, muito usada em fotos"],
    ["o_1aF54DO60", "Young and Beautiful", "Lana Del Rey", 146, "dramática, orquestra"],
    ["m0NZ-aH0G1g", "Sailor Song", "Gigi Perez", 63, "voz e violão, muito usada em fotos"],
    ["wGF7PswOENQ", "The Night We Met", "Lord Huron", 86, "nostálgica, muito usada em fotos"],
    ["Oextk-If8HQ", "Somewhere Only We Know", "Keane", 112, "clássico emocional"],
    ["NgsWGfUlwJI", "Glimpse of Us", "Joji", 163, "piano e voz, vai crescendo"],
    ["WcKSPyhrGWc", "Falling", "Harry Styles", 148, "piano e voz"],
    ["GAFwrXOsL68", "Space Song", "Beach House", 81, "sonhadora, muito usada em fotos"],
    ["ImKY6TZEyrI", "Fade Into You", "Mazzy Star", 40, "lenta, anos 90"],
    ["L4mB0WxxhW8", "Another Love", "Tom Odell", 187, "piano, vai crescendo"],
    ["xrcMgO2fgpA", "Someone You Loved", "Lewis Capaldi", 13, "balada muito conhecida"],
    ["k4V3Mo61fJM", "Fix You", "Coldplay", 171, "clássico, vai crescendo"],
    ["8XZ7dKan--4", "golden hour", "JVKE", 40, "romântica, piano"],
    ["GDND88fqt1o", "Those Eyes", "New West", 47, "romântica e calma"],
    ["mtf7hC17IBM", "All I Want", "Kodaline", 27, "balada emocional"],
]


def musica_insta(m):
    """Uma música conferida ({id do YouTube, nome, artista, início em segundos, nota, volume}) ou None."""
    if not isinstance(m, dict) or not re.fullmatch(r"[\w-]{11}", str(m.get("id") or "")):
        return None
    nome, artista = (" ".join(str(m.get(k) or "").split())[:80] for k in ("nome", "artista"))
    if not nome or not artista:
        return None
    return {"id": m["id"], "nome": nome, "artista": artista, "inicio": int(_num(m.get("inicio"), 0, 3600, 0)),
            "nota": str(m.get("nota") or "")[:80], "volume": int(_num(m.get("volume"), 5, 100, 22))}


def musicas_insta():
    try:
        with open(os.path.join(editor.PASTA_MUSICAS, ARQ_INSTA), encoding="utf-8") as fh:
            L = json.load(fh)
        if not isinstance(L, list):
            raise ValueError
    except (OSError, ValueError):
        L = [dict(zip(("id", "nome", "artista", "inicio", "nota"), m)) for m in INSTA_PADRAO]
    vistas, out = set(), []
    for m in map(musica_insta, L):
        if m and m["id"] not in vistas:
            vistas.add(m["id"])
            out.append(m)
    return out


def mudar_musicas_insta(acao, d):
    """acao: nova, tirar ou inicio. Devolve a lista nova; erro de preenchimento vira RuntimeError com a frase para o painel."""
    L = musicas_insta()
    if acao == "nova":
        link = str(d.get("link") or "").strip()
        yt = re.search(r"(?:[?&]v=|youtu\.be/|/shorts/|/embed/)([\w-]{11})(?![\w-])", link)
        m = musica_insta({**d, "id": yt.group(1) if yt else ""})
        if not m:
            raise RuntimeError("Preencha o nome, o artista e um link do YouTube.")
        if any(x["id"] == m["id"] for x in L):
            raise RuntimeError("Essa música já está na lista.")
        ini = re.search(r"[?&]t=(\d+)", link)
        m.update(inicio=int(ini.group(1)) if ini else m["inicio"], nota=m["nota"] or "adicionada por você")
        L.insert(0, m)
    elif acao == "tirar":
        L = [x for x in L if x["id"] != d.get("id")]
    elif acao == "inicio":
        for x in L:
            if x["id"] == d.get("id"):
                x["inicio"] = int(_num(d.get("inicio"), 0, 3600, x["inicio"]))
    else:
        raise RuntimeError("Não entendi o pedido.")
    os.makedirs(editor.PASTA_MUSICAS, exist_ok=True)
    f = os.path.join(editor.PASTA_MUSICAS, ARQ_INSTA)
    with open(f + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(L, fh, ensure_ascii=False, indent=1)
    editor.trocar(f + ".tmp", f)
    return L


def eh_slideshow(pasta):
    return bool(pasta) and os.path.isfile(os.path.join(pasta, ARQ))


def ler(pasta):
    try:
        with open(os.path.join(pasta, ARQ), encoding="utf-8") as fh:
            return normalizar(json.load(fh))
    except (OSError, ValueError):
        return normalizar({})


def gravar(pasta, d):
    d = normalizar(d)
    os.makedirs(os.path.join(pasta, FOTOS), exist_ok=True)
    f = os.path.join(pasta, ARQ)
    with open(f + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    editor.trocar(f + ".tmp", f)
    return d


def caminho_foto(pasta, nome):
    nome = _foto_ok(nome)
    f = os.path.join(pasta, FOTOS, nome) if nome else ""
    return f if f and os.path.isfile(f) else ""


def primeira_foto(pasta):
    return next((f for f in (caminho_foto(pasta, s["foto"]) for s in ler(pasta)["slides"]) if f), "")


def miniatura(foto, saida):
    from PIL import Image, ImageOps
    ImageOps.fit(ImageOps.exif_transpose(Image.open(foto)).convert("RGB"), (240, 426), Image.LANCZOS).save(saida, quality=85)


def fotos_originais(pasta):
    return [f for f in (caminho_foto(pasta, s["foto"]) for s in ler(pasta)["slides"]) if f]


def guardar_foto(pasta, origem, nome="", print_=False):
    """Confere a imagem enviada e guarda em "fotos" com um nome que ainda não existe. Devolve o nome."""
    from PIL import Image, ImageOps
    d = os.path.join(pasta, FOTOS)
    os.makedirs(d, exist_ok=True)
    im = ImageOps.exif_transpose(Image.open(origem)).convert("RGB")
    base = re.sub(r"[^\w -]", "", os.path.splitext(os.path.basename(nome or ""))[0]).strip()[:40] or "foto"
    base = ("print " if print_ and not base.lower().startswith("print") else "") + base
    alvo, k = base + ".jpg", 2
    while os.path.exists(os.path.join(d, alvo)):
        alvo, k = f"{base} ({k}).jpg", k + 1
    if max(im.size) > 4000:
        im.thumbnail((4000, 4000))
    im.save(os.path.join(d, alvo), quality=95, subsampling=0)
    return alvo


def imagens_prontas(pasta):
    d = os.path.join(pasta, CARROSSEL)
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(".jpg")] if os.path.isdir(d) else []


def do_banco(lote):
    """Lote do Banco de Copies (o JSON do ler_slideshow / botão "Copiar lote pro Flow") -> slideshow sem as fotos."""
    if isinstance(lote, str):
        a, b = lote.find("{"), lote.rfind("}")
        try:
            lote = json.loads(lote[a:b + 1])
        except ValueError:
            raise RuntimeError("Não consegui ler esse lote. Copie de novo no Banco de Copies, do começo ao fim.")
    ims = lote.get("imagens") if isinstance(lote, dict) else None
    if not isinstance(ims, list) or not ims:
        raise RuntimeError("Esse texto não tem as imagens do slideshow. Use o lote de um slideshow, não de um vídeo.")
    linhas = lambda t: "\n".join(x.strip() for x in str(t or "").split(" / "))  # noqa: E731
    return normalizar({
        "estilo": ESTILO_DO_BANCO.get(lote.get("estilo"), "contorno"), "codigo": lote.get("codigo"),
        "legenda_post": lote.get("legenda"),
        "slides": [{"tipo": i.get("tipo"), "texto": linhas(i.get("texto")), "caixa": linhas(i.get("caixa")),
                    "prompt": i.get("prompt"), "qual_print": i.get("qual_print")} for i in ims if isinstance(i, dict)]})


# =================================================================== texto
def fontes():
    return [FONTE_PADRAO] + list(editor.FONTES_HEADLINE)


def _arquivo_fonte(nome):
    if nome not in editor.FONTES_HEADLINE:
        arial = next((f for f in ARIAL if os.path.isfile(f)), None)
        if arial:
            return arial
        nome = "Inter"
    return os.path.join(editor.PASTA_FONTES, editor.FONTES_HEADLINE[nome])


@functools.lru_cache(maxsize=64)
def _fonte(nome, tam):
    from PIL import ImageFont
    return ImageFont.truetype(_arquivo_fonte(nome), tam)


def bloco_texto(texto, estilo, fonte_nome, tam, larg_max=930):
    """Desenha o texto quebrado em linhas, centralizado, e devolve só o bloco (RGBA) já no tamanho final."""
    from PIL import Image, ImageDraw, ImageFilter
    K = 2
    t = max(8, int(round(tam * K)))
    fonte = _fonte(fonte_nome, t)
    _, topo_cap, _, base_cap = fonte.getbbox("H")
    alt_cap = base_cap - topo_cap
    emoji = max(8, int(alt_cap * 1.27))
    avanco = emoji * 1.08
    regua = ImageDraw.Draw(Image.new("L", (1, 1)))

    def largura(ln):
        return sum(regua.textlength(x, font=fonte) if k == "t" else avanco for k, x in editor._pedacos(ln))

    def quebrar(par, limite):
        out, atual = [], ""
        for p in par.split():
            junto = (atual + " " + p).strip()
            if not atual or largura(junto) <= limite:
                atual = junto
            else:
                out.append(atual)
                atual = p
        return out + [atual]

    linhas = []
    for par in (texto or "").replace("\r", "").strip().split("\n"):
        ls = quebrar(par, larg_max * K)
        if len(ls) > 1:                     # linhas parecidas em vez de uma palavra sozinha no fim: a menor largura que dá o mesmo número de linhas
            menor, maior = max(largura(p) for p in par.split()), larg_max * K
            for _ in range(12):
                meio = (menor + maior) / 2
                if len(quebrar(par, meio)) <= len(ls):
                    maior = meio
                else:
                    menor = meio
            ls = quebrar(par, maior)
        linhas += ls
    if not any(linhas):
        return None
    com_fundo = estilo in ("caixa", "faixa")
    passo = t * (1.64 if com_fundo else 1.4)
    pad = int(t * (0.57 if com_fundo else 0.35))
    larguras = [largura(x) for x in linhas]
    w = int(max(larguras) + 2 * pad)
    h = int(passo * len(linhas) + (0 if com_fundo else pad))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    centros = [passo * (i + 0.5) + (0 if com_fundo else pad / 2) for i in range(len(linhas))]
    if com_fundo:
        d = ImageDraw.Draw(im)
        cor = (255, 255, 255, 255) if estilo == "caixa" else (0, 0, 0, 235)
        for ln, lw, cy in zip(linhas, larguras, centros):
            if ln:
                d.rounded_rectangle((w / 2 - lw / 2 - pad, cy - t * 0.69, w / 2 + lw / 2 + pad, cy + t * 0.69),
                                    radius=int(t * 0.24), fill=cor)

    def escrever(alvo, cor, traco=0, cor_traco=None, com_emoji=True, dx=0, dy=0):
        d = ImageDraw.Draw(alvo)
        for ln, lw, cy in zip(linhas, larguras, centros):
            x, y = w / 2 - lw / 2 + dx, cy - (topo_cap + base_cap) / 2 + dy
            for k, s in editor._pedacos(ln):
                if k == "t":
                    d.text((x, y), s, font=fonte, fill=cor, stroke_width=traco, stroke_fill=cor_traco)
                    x += d.textlength(s, font=fonte)
                else:
                    e = editor._emoji(s, emoji) if com_emoji else None
                    if e is not None:
                        alvo.alpha_composite(e, (max(0, int(x + (avanco - e.width) / 2)), max(0, int(cy - emoji / 2 + dy))))
                    x += avanco

    if estilo in ("contorno", "sombra"):
        forca = 150 if estilo == "contorno" else 235
        sombra = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        tr = int(t * 0.08) if estilo == "contorno" else int(t * 0.04)
        escrever(sombra, (0, 0, 0, forca), tr, (0, 0, 0, forca), com_emoji=False, dy=t * 0.03)
        im = Image.alpha_composite(im, sombra.filter(ImageFilter.GaussianBlur(t * (0.05 if estilo == "contorno" else 0.1))))
    if estilo == "contorno":
        # o contorno de todas as letras vem antes: assim ele não invade a letra vizinha
        escrever(im, (0, 0, 0, 255), max(1, int(round(t * 0.082))), (0, 0, 0, 255), com_emoji=False)
    escrever(im, (0, 0, 0, 255) if estilo == "caixa" else (255, 255, 255, 255))
    return im.resize((max(1, w // K), max(1, h // K)), Image.LANCZOS)


def bloco_do_slide(s, geral):
    """Texto do slide e, embaixo, a caixinha branca com o comentário sobre o app."""
    from PIL import Image
    tam = float(s.get("tamanho") or geral["tamanho"])
    if s["caixa"].strip() and not s.get("tamanho"):
        tam *= 0.87                         # na foto do app o texto é um pouco menor, para caber acima do celular
    ap, titulo, resto = geral.get("apoio"), s["texto"], ""
    capa = bool(geral["slides"]) and s is geral["slides"][0]
    if ap and not s.get("tamanho") and not capa:         # a capa é toda título; no resto, a primeira linha é o título
        titulo, _, resto = s["texto"].strip().partition("\n")
    # texto com tamanho próprio menor que o apoio (o CTA discreto do fim) sai na fonte de apoio
    fonte = ap["fonte"] if ap and s.get("tamanho") and tam <= ap["tamanho"] else geral["fonte"]
    partes = [bloco_texto(titulo, geral["estilo"], fonte, tam)]
    if resto.strip():
        partes.append(bloco_texto(resto, geral["estilo"], ap["fonte"], ap["tamanho"], 900))
    if s["caixa"].strip():
        partes.append(bloco_texto(s["caixa"], "caixa", ap["fonte"] if ap else geral["fonte"], ap["tamanho"] * 0.86 if ap else tam * 0.78, 880))
    partes = [p for p in partes if p]
    if not partes:
        return None
    vao = 10
    im = Image.new("RGBA", (max(p.width for p in partes), sum(p.height for p in partes) + vao * (len(partes) - 1)), (0, 0, 0, 0))
    y = 0
    for p in partes:
        im.alpha_composite(p, ((im.width - p.width) // 2, y))
        y += p.height + vao
    if im.height > H * 0.86:                # texto comprido demais: encolhe até caber na tela
        k = H * 0.86 / im.height
        im = im.resize((max(1, int(im.width * k)), int(im.height * k)), Image.LANCZOS)
    return im


def altura_automatica(foto, s, bloco, tela, indice):
    """Centro do texto (em % da altura): acima do celular, no peito de quem aparece ou no pedaço mais liso da foto."""
    alt = bloco.height / H * 100
    minimo = 9 + alt / 2                    # abaixo da barra de cima do Instagram
    if tela or s["tipo"] == "app" or s["caixa"].strip():
        fim = min(p[1] for p in tela) * 100 - 1.6 if tela else 36
        return round(max(minimo, fim - alt / 2), 1)
    tipo = s["tipo"] or ("avatar" if indice == 0 else "objeto")
    if tipo == "avatar":
        return round(max(minimo, min(78 - alt / 2, 53.5 + alt / 2)), 1)
    g = np.asarray(foto.convert("L").resize((108, 192)), dtype=np.float32)
    det = np.zeros_like(g)
    det[1:] += np.abs(np.diff(g, axis=0))
    det[:, 1:] += np.abs(np.diff(g, axis=1))
    # pele (rosto, mãos) conta como muito detalhe: o texto desvia do rosto mesmo sem saber o tipo da foto
    c = np.asarray(foto.resize((108, 192)), dtype=np.int16)
    R, G, B = c[..., 0], c[..., 1], c[..., 2]
    det += ((R > 95) & (G > 40) & (R > G + 14) & (G > B) & (R - B > 30)) * 14.0
    margem = max(4, int((1080 - bloco.width) / 20))
    por_linha = det[:, margem:108 - margem].mean(axis=1)
    acum = np.concatenate([[0], np.cumsum(por_linha)])
    n = max(1, int(round(alt / 100 * 192)))
    melhor, nota_melhor = 36.0, None
    for topo in range(int(0.12 * 192), max(int(0.12 * 192) + 1, int(0.80 * 192) - n)):
        centro = (topo + n / 2) / 192 * 100
        nota = (acum[min(192, topo + n)] - acum[topo]) / n + 0.13 * abs(centro - 36)
        if nota_melhor is None or nota < nota_melhor:
            melhor, nota_melhor = centro, nota
    return round(max(minimo, melhor), 1)


# =================================================================== print do app na tela do celular
def _claro(a, limiar):
    return (a.min(axis=2) >= limiar) & (a.max(axis=2) - a.min(axis=2) <= 34)


def _manchas(m):
    """Regiões ligadas de uma máscara pequena: lista de (ys, xs)."""
    alt, larg = m.shape
    livre = m.copy()
    out = []
    for y0, x0 in zip(*np.nonzero(m)):
        if not livre[y0, x0]:
            continue
        livre[y0, x0] = False
        pilha, pts = [(int(y0), int(x0))], []
        while pilha:
            y, x = pilha.pop()
            pts.append((y, x))
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < alt and 0 <= nx < larg and livre[ny, nx]:
                    livre[ny, nx] = False
                    pilha.append((ny, nx))
        a = np.array(pts)
        out.append((a[:, 0], a[:, 1]))
    return out


def _reta(u, v, semente=3):
    """v = a*u + b que passa pelo maior número de pontos (dedo na frente da borda não atrapalha)."""
    if len(u) < 8:
        return None
    rng = np.random.default_rng(semente)
    i, j = rng.integers(0, len(u), 400), rng.integers(0, len(u), 400)
    ok = np.abs(u[i] - u[j]) > (u.max() - u.min()) * 0.25
    i, j = i[ok], j[ok]
    if not len(i):
        return None
    a = (v[i] - v[j]) / (u[i] - u[j])
    b = v[i] - a * u[i]
    perto = np.abs(v[None, :] - (a[:, None] * u[None, :] + b[:, None])) < 3
    k = int(perto.sum(axis=1).argmax())
    dentro = perto[k]
    if dentro.sum() < max(8, len(u) * 0.2):
        return None
    return np.polyfit(u[dentro], v[dentro], 1)


def achar_tela(foto):
    """Cantos (0 a 1: cima-esq, cima-dir, baixo-dir, baixo-esq) da tela branca de um celular na foto, ou None."""
    a = np.asarray(foto.convert("RGB"), dtype=np.int16)
    alt, larg = a.shape[:2]
    P = 5
    peq = a[:alt // P * P, :larg // P * P].reshape(alt // P, P, larg // P, P, 3).mean(axis=(1, 3))
    ph, pw = peq.shape[:2]
    melhor = None
    for limiar in (236, 222, 205, 188):
        for ys, xs in _manchas(_claro(peq, limiar)):
            n = len(ys)
            if n < 0.02 * ph * pw or n > 0.5 * ph * pw:
                continue
            y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            if y0 <= 1 or x0 <= 1 or x1 >= pw - 2 or not 1.3 <= bh / bw <= 2.9 or n / (bw * bh) < 0.62:
                continue
            nota = n * (n / (bw * bh))
            if melhor is None or nota > melhor[0] * 1.02:
                melhor = (nota, limiar, y0, y1, x0, x1, ys, xs)
        if melhor:
            break
    if not melhor:
        return None
    _, limiar, y0, y1, x0, x1, ys, xs = melhor
    area = np.zeros((ph + 2, pw + 2), bool)
    area[ys + 1, xs + 1] = True
    area = (area[1:-1, 1:-1] | area[:-2, 1:-1] | area[2:, 1:-1] | area[1:-1, :-2] | area[1:-1, 2:])
    m = np.zeros((alt, larg), bool)
    m[:ph * P, :pw * P] = np.repeat(np.repeat(area, P, 0), P, 1)
    m &= _claro(a, limiar - 22)
    Y0, Y1, X0, X1 = y0 * P, (y1 + 1) * P, x0 * P, (x1 + 1) * P
    linhas = np.arange(int(Y0 + 0.12 * (Y1 - Y0)), int(Y0 + 0.88 * (Y1 - Y0)))
    colunas = np.arange(int(X0 + 0.18 * (X1 - X0)), int(X0 + 0.82 * (X1 - X0)))
    linhas, colunas = linhas[m[linhas].any(axis=1)], colunas[m[:, colunas].any(axis=0)]
    if len(linhas) < 20 or len(colunas) < 20:
        return None
    esq, dir_ = m[linhas].argmax(axis=1), larg - 1 - m[linhas][:, ::-1].argmax(axis=1)
    cima, baixo = m[:, colunas].argmax(axis=0), alt - 1 - m[::-1][:, colunas].argmax(axis=0)
    rs = [_reta(linhas.astype(float), esq.astype(float)), _reta(linhas.astype(float), dir_.astype(float)),
          _reta(colunas.astype(float), cima.astype(float)), _reta(colunas.astype(float), baixo.astype(float))]
    if any(r is None for r in rs):
        return None
    # entalhe (notch) no topo: no meio, a borda que aparece é a de baixo dele. O topo da tela é o das duas pontas
    # (entre o canto arredondado e o entalhe): usa a inclinação da borda de baixo e o ponto mais alto que se repete
    pontas = np.arange(int(X0 + 0.08 * (X1 - X0)), int(X0 + 0.92 * (X1 - X0)))
    pontas = pontas[m[:, pontas].any(axis=0)]
    alturas = m[:, pontas].argmax(axis=0) - rs[3][0] * pontas
    topo = float(np.percentile(alturas, 5))
    if (np.abs(alturas - topo) < 5).sum() >= 10 and topo < np.median(alturas) - 6:
        rs[2] = np.array([rs[3][0], topo])
    f = 1.5                                 # um pouquinho para fora: não sobra fio branco em volta
    rs[0][1] -= f
    rs[1][1] += f
    rs[2][1] -= f
    rs[3][1] += f

    def cruza(vert, hor):                   # x = a*y + b  com  y = c*x + d
        (a1, b1), (c1, d1) = vert, hor
        x = (a1 * d1 + b1) / (1 - a1 * c1)
        return [x / larg, (c1 * x + d1) / alt]
    q = [cruza(rs[0], rs[2]), cruza(rs[1], rs[2]), cruza(rs[1], rs[3]), cruza(rs[0], rs[3])]
    return [[round(float(x), 5), round(float(y), 5)] for x, y in q] if _tela_ok(q) else None


def _dentro(q, w, h, x0, y0):
    """Máscara w×h dos pontos dentro do quadrilátero (em pixels, deslocado de x0,y0)."""
    from PIL import Image, ImageDraw
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).polygon([((x - x0) * 2, (y - y0) * 2) for x, y in q], fill=255)
    return m.resize((w, h), Image.LANCZOS)


def por_na_tela(foto, print_im, tela):
    """Cola o print na tela do celular, na perspectiva dela. Dedo e borda na frente da tela branca continuam na frente."""
    from PIL import Image, ImageDraw, ImageFilter
    larg, alt = foto.size
    q = [(x * larg, y * alt) for x, y in tela]
    x0, y0 = int(max(0, min(p[0] for p in q) - 2)), int(max(0, min(p[1] for p in q) - 2))
    x1, y1 = int(min(larg, max(p[0] for p in q) + 3)), int(min(alt, max(p[1] for p in q) + 3))
    w, h = x1 - x0, y1 - y0
    if w < 10 or h < 10:
        return foto
    dist = lambda a, b: float(np.hypot(a[0] - b[0], a[1] - b[1]))  # noqa: E731
    lw = max(20, int(2 * (dist(q[0], q[1]) + dist(q[3], q[2])) / 2))
    lh = max(20, int(2 * (dist(q[0], q[3]) + dist(q[1], q[2])) / 2))
    # o print cobre a tela toda; se sobrar, corta embaixo (em cima ficam o relógio e o topo do app)
    pr = print_im.convert("RGB")
    k = max(lw / pr.width, lh / pr.height)
    pr = pr.resize((max(lw, round(pr.width * k)), max(lh, round(pr.height * k))), Image.LANCZOS)
    e = (pr.width - lw) // 2
    pr = pr.crop((e, 0, e + lw, lh))
    destino = [(x - x0, y - y0) for x, y in q]
    M, r = [], []
    for (u, v), (x, y) in zip([(0, 0), (lw, 0), (lw, lh), (0, lh)], destino):
        M += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        r += [u, v]
    c = np.linalg.solve(np.array(M, float), np.array(r, float))
    colado = pr.transform((w, h), Image.PERSPECTIVE, c, Image.BICUBIC)
    recorte = foto.crop((x0, y0, x1, y1)).convert("RGB")
    dentro = _dentro(q, w, h, x0, y0)
    a = np.asarray(recorte, dtype=np.int16)
    ma = np.asarray(dentro) > 127
    # tela branca (foto gerada): o que não é branco e encosta na borda da tela é dedo ou moldura, e fica na frente
    brilho = a.min(axis=2)[ma]
    ref = float(np.percentile(brilho, 75)) if brilho.size else 0
    claro = _claro(a, max(120, ref - 45)) if ref > 185 else np.zeros(ma.shape, bool)
    if ma.any() and (claro & ma).sum() > 0.55 * ma.sum():
        P = 2
        ph, pw = -(-h // P), -(-w // P)
        cheio = np.zeros((ph * P, pw * P), bool)
        cheio[:h, :w] = ma & ~claro
        fora = np.zeros((ph * P, pw * P), bool)
        fora[:h, :w] = ~ma
        obst = cheio.reshape(ph, P, pw, P).any(axis=(1, 3))
        borda = fora.reshape(ph, P, pw, P).any(axis=(1, 3))
        borda[[0, -1]] = True
        borda[:, [0, -1]] = True
        viz = borda.copy()
        viz[1:] |= borda[:-1]
        viz[:-1] |= borda[1:]
        viz[:, 1:] |= borda[:, :-1]
        viz[:, :-1] |= borda[:, 1:]
        frente = np.zeros((ph, pw), bool)
        for ys, xs in _manchas(obst):
            if viz[ys, xs].any():
                frente[ys, xs] = True
        frente = np.repeat(np.repeat(frente, P, 0), P, 1)[:h, :w] & cheio[:h, :w]
        fr = Image.fromarray((frente * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
        masc = np.asarray(dentro, dtype=np.float32) * (1 - np.asarray(fr, dtype=np.float32) / 255)
        masc = Image.fromarray(masc.astype(np.uint8))
    else:                                   # tela com alguma coisa: cobre inteira, com os cantos arredondados
        canto = Image.new("L", (lw, lh), 0)
        ImageDraw.Draw(canto).rounded_rectangle((0, 0, lw - 1, lh - 1), radius=int(lw * 0.13), fill=255)
        masc = canto.transform((w, h), Image.PERSPECTIVE, c, Image.BICUBIC)
    fim = foto.copy()
    fim.paste(colado, (x0, y0), masc)
    return fim


# =================================================================== slide pronto
@functools.lru_cache(maxsize=24)
def _foto_base(caminho, _mtime):
    """Foto em 1080x1920, cortando o que sobra (sem distorcer)."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
    return ImageOps.fit(im, (W, H), Image.LANCZOS, centering=(0.5, 0.5))


@functools.lru_cache(maxsize=24)
def _tela_da_foto(caminho, _mtime):
    return achar_tela(_foto_base(caminho, _mtime))


@functools.lru_cache(maxsize=12)
def _com_print(foto, mf, print_, mp, tela):
    from PIL import Image, ImageOps
    return por_na_tela(_foto_base(foto, mf), ImageOps.exif_transpose(Image.open(print_)), [list(p) for p in tela])


def desenhar(pasta, geral, indice):
    """Um slide inteiro. Devolve (imagem 1080x1920, o que foi decidido sozinho: altura do texto e tela do celular)."""
    from PIL import Image
    s = geral["slides"][indice]
    f = caminho_foto(pasta, s["foto"])
    info = {"y": s["y"], "tela": s["tela"], "avisos": []}
    if f:
        mf = os.path.getmtime(f)
        im = _foto_base(f, mf)
        p = caminho_foto(pasta, s["print"])
        if s["tipo"] == "app" or p:
            info["tela"] = s["tela"] or _tela_da_foto(f, mf)
        if p and info["tela"]:
            im = _com_print(f, mf, p, os.path.getmtime(p), tuple(tuple(x) for x in info["tela"]))
        elif p:
            info["avisos"].append("não achei a tela branca do celular: marque os 4 cantos")
        elif s["tipo"] == "app":
            info["avisos"].append("falta o print do app na tela do celular")
        im = im.copy()
    else:
        im = Image.new("RGB", (W, H), (38, 34, 48))
        info["avisos"].append("sem foto")
    b = bloco_do_slide(s, geral)
    if b:
        if info["y"] is None:
            info["y"] = altura_automatica(im, s, b, info["tela"], indice)
        topo = int(max(8, min(H - 8 - b.height, info["y"] / 100 * H - b.height / 2)))
        im.paste(b, ((W - b.width) // 2, topo), b)
        info["bloco"] = [round(topo / H * 100, 2), round((topo + b.height) / H * 100, 2)]
    return im, info


def faltando(pasta, d):
    """O que impede de montar (lista de frases, vazia = pode montar)."""
    if not d["slides"]:
        return ["Adicione as fotos do slideshow."]
    sem = [str(i) for i, s in enumerate(d["slides"], 1) if not caminho_foto(pasta, s["foto"])]
    return [f"Falta a foto {'do slide' if len(sem) == 1 else 'dos slides'} {', '.join(sem)}."] if sem else []


# =================================================================== vídeo
def montar(pasta, saida, log=print, qualidade="alta"):
    """Desenha os slides, grava as imagens do carrossel e monta o vídeo. Devolve avisos, duração e música usada."""
    d = ler(pasta)
    erro = faltando(pasta, d)
    if erro:
        raise RuntimeError(" ".join(erro))
    trab, car = os.path.join(pasta, "_trabalho"), os.path.join(pasta, CARROSSEL)
    os.makedirs(trab, exist_ok=True)
    os.makedirs(car, exist_ok=True)
    avisos, quadros, n = [], [], len(d["slides"])
    for i, s in enumerate(d["slides"]):
        log(f"Desenhando o slide {i + 1} de {n}…")
        im, info = desenhar(pasta, d, i)
        im.save(os.path.join(trab, f"slide_{i + 1:02d}.png"), compress_level=1)
        im.save(os.path.join(trab, f"slide_{i + 1:02d}.jpg"), quality=94, subsampling=0)
        avisos += [f"Slide {i + 1}: {a}" for a in info["avisos"]]
        quadros.append(max(1, round(float(s["segundos"] or d["segundos"]) * FPS)))
    for f in os.listdir(car):               # sobras de quando havia mais slides
        if re.fullmatch(r"\d\d\.jpg", f):
            os.remove(os.path.join(car, f))
    for i in range(n):
        editor.trocar(os.path.join(trab, f"slide_{i + 1:02d}.jpg"), os.path.join(car, f"{i + 1:02d}.jpg"))
    dur = sum(quadros) / FPS

    log("Preparando o som…")
    mus, filtro_som = d["musica"], ""
    fim = max(0.0, dur - 0.6)
    arquivo = os.path.join(editor.PASTA_MUSICAS, os.path.basename(mus))
    if mus not in trilhas.TRILHAS and mus != "@nenhuma" and not os.path.isfile(arquivo):
        avisos.append(f"não achei a música {os.path.basename(mus)}: usei a trilha {trilhas.TRILHAS[SOM_PADRAO][0]}")
        mus = SOM_PADRAO
    if mus == "@nenhuma":
        som = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    else:
        if mus in trilhas.TRILHAS:
            trilhas.gerar(mus, dur + 0.2, os.path.join(trab, "som.wav"))
            som = ["-i", "som.wav"]
        else:
            som = ["-stream_loop", "-1", "-i", arquivo]
        filtro_som = f"loudnorm=I={d['volume']}:TP=-1.5:LRA=11,afade=t=out:st={fim:.3f}:d=0.6,"

    log("Montando o vídeo…")
    entradas, cadeia = [], []
    for i, q in enumerate(quadros):
        entradas += ["-loop", "1", "-framerate", str(FPS), "-t", f"{q / FPS + 0.2:.3f}", "-i", f"slide_{i + 1:02d}.png"]
        cadeia.append(f"[{i}:v]trim=end_frame={q},setpts=PTS-STARTPTS,scale=out_color_matrix=bt709:out_range=tv,"
                      f"format=yuv420p,setsar=1[v{i}]")
    cadeia.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]")
    cadeia.append(f"[{n}:a]{filtro_som}aresample=44100,aformat=channel_layouts=stereo,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[a]")
    crf = {"alta": "17", "normal": "19", "leve": "23"}.get(qualidade, "19")

    def args(chip):
        cod = editor.codificador(chip, crf, "medium", editor.TAXA_FINAL.get(qualidade, 8000), W, H, FPS)
        if not chip:
            cod += ["-tune", "stillimage"]
        return [*entradas, *som, "-filter_complex", ";".join(cadeia), "-map", "[v]", "-map", "[a]", "-r", str(FPS), *cod,
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                "-c:a", "aac", "-b:a", "128k", "-t", f"{dur:.3f}", "-movflags", "+faststart", "slideshow.mp4"]
    editor.ff_video(args, cwd=trab)
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
    editor.trocar(os.path.join(trab, "slideshow.mp4"), saida, mover=True)
    for f in os.listdir(trab):
        if f.startswith(("slide_", "som.")):
            os.remove(os.path.join(trab, f))
    return {"avisos": avisos, "duracao": round(dur, 1), "musica_usada": mus, "fotos": n}


if __name__ == "__main__":
    if len(sys.argv) != 3 or not eh_slideshow(sys.argv[1]):
        print(__doc__)
        sys.exit(1)
    print(json.dumps(montar(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])), ensure_ascii=False))
