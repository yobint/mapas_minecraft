"""
minecraft_export.py — Escreve o terreno calculado direto num mundo do
Minecraft: Java Edition (arquivos .mca da pasta saves), SEM mods e SEM
bibliotecas externas além do NumPy.

Compatível com:
  * Minecraft Java 26.x (novo layout: dimensions/minecraft/overworld/,
    data/minecraft/world_gen_settings.dat, players/data/, paleta 26.x)
  * Minecraft Java 1.18 a 1.21 (layout clássico: region/, level.dat,
    playerdata/, paleta 1.21 DataVersion 3953)
"""

from __future__ import annotations

import gzip
import io
import json
import os
import shutil
import struct
import time
import zipfile
import zlib
from pathlib import Path

import numpy as np

import calculo as C

DATA_VERSION_121 = 3953          # fallback para mundos 1.18–1.21
Y_MIN_MUNDO = -64
SECOES = range(-4, 20)           # seções de 16 blocos: Y -64 .. 319


# ============================================================
# NBT (Named Binary Tag) — leitura e escrita
# Representação: cada tag é uma tupla (tipo, valor)
#   compound -> dict nome -> (tipo, valor)
#   list     -> (tipo_dos_itens, [valores])
# ============================================================
TAG_END, TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG, TAG_FLOAT, TAG_DOUBLE, \
    TAG_BYTE_ARRAY, TAG_STRING, TAG_LIST, TAG_COMPOUND, TAG_INT_ARRAY, TAG_LONG_ARRAY = range(13)


def _ler_payload(f: io.BytesIO, t: int):
    if t == TAG_BYTE:
        return struct.unpack(">b", f.read(1))[0]
    if t == TAG_SHORT:
        return struct.unpack(">h", f.read(2))[0]
    if t == TAG_INT:
        return struct.unpack(">i", f.read(4))[0]
    if t == TAG_LONG:
        return struct.unpack(">q", f.read(8))[0]
    if t == TAG_FLOAT:
        return struct.unpack(">f", f.read(4))[0]
    if t == TAG_DOUBLE:
        return struct.unpack(">d", f.read(8))[0]
    if t == TAG_BYTE_ARRAY:
        n = struct.unpack(">i", f.read(4))[0]
        return f.read(n)
    if t == TAG_STRING:
        n = struct.unpack(">H", f.read(2))[0]
        return f.read(n).decode("utf-8", errors="replace")
    if t == TAG_LIST:
        et, n = struct.unpack(">bi", f.read(5))
        return (et, [_ler_payload(f, et) for _ in range(n)])
    if t == TAG_COMPOUND:
        d = {}
        while True:
            tt = f.read(1)[0]
            if tt == TAG_END:
                return d
            nome = _ler_payload(f, TAG_STRING)
            d[nome] = (tt, _ler_payload(f, tt))
    if t == TAG_INT_ARRAY:
        n = struct.unpack(">i", f.read(4))[0]
        return np.frombuffer(f.read(4 * n), dtype=">i4").astype(np.int32)
    if t == TAG_LONG_ARRAY:
        n = struct.unpack(">i", f.read(4))[0]
        return np.frombuffer(f.read(8 * n), dtype=">i8").astype(np.int64)
    raise ValueError(f"Tag NBT desconhecida: {t}")


def ler_nbt(dados: bytes):
    f = io.BytesIO(dados)
    t = f.read(1)[0]
    _ler_payload(f, TAG_STRING)          # nome da raiz (geralmente vazio)
    return t, _ler_payload(f, t)


def _escrever_payload(b: bytearray, t: int, v) -> None:
    if t == TAG_BYTE:
        b += struct.pack(">b", v)
    elif t == TAG_SHORT:
        b += struct.pack(">h", v)
    elif t == TAG_INT:
        b += struct.pack(">i", v)
    elif t == TAG_LONG:
        b += struct.pack(">q", v)
    elif t == TAG_FLOAT:
        b += struct.pack(">f", v)
    elif t == TAG_DOUBLE:
        b += struct.pack(">d", v)
    elif t == TAG_BYTE_ARRAY:
        b += struct.pack(">i", len(v)) + bytes(v)
    elif t == TAG_STRING:
        s = v.encode("utf-8")
        b += struct.pack(">H", len(s)) + s
    elif t == TAG_LIST:
        et, itens = v
        b += struct.pack(">bi", et if itens else (et or TAG_END), len(itens))
        for it in itens:
            _escrever_payload(b, et, it)
    elif t == TAG_COMPOUND:
        for nome, (tt, vv) in v.items():
            b += struct.pack(">b", tt)
            _escrever_payload(b, TAG_STRING, nome)
            _escrever_payload(b, tt, vv)
        b += b"\x00"
    elif t == TAG_INT_ARRAY:
        arr = np.asarray(v, dtype=">i4")
        b += struct.pack(">i", arr.size) + arr.tobytes()
    elif t == TAG_LONG_ARRAY:
        arr = np.asarray(v, dtype=">i8")
        b += struct.pack(">i", arr.size) + arr.tobytes()
    else:
        raise ValueError(f"Tag NBT desconhecida: {t}")


def escrever_nbt(raiz: dict) -> bytes:
    b = bytearray(b"\x0a\x00\x00")       # TAG_Compound com nome vazio
    _escrever_payload(b, TAG_COMPOUND, raiz)
    return bytes(b)


def _str(s):  return (TAG_STRING, s)
def _int(i):  return (TAG_INT, int(i))
def _long(i): return (TAG_LONG, int(i))
def _byte(i): return (TAG_BYTE, int(i))


# ============================================================
# BLOCOS
# ============================================================
# Só colocamos propriedades onde elas diferem do estado padrão do bloco
# (oak_leaves com persistent=true para as folhas não sumirem).
BLOCOS = [
    ("minecraft:air", {}),
    ("minecraft:bedrock", {}),
    ("minecraft:stone", {}),
    ("minecraft:dirt", {}),
    ("minecraft:grass_block", {}),
    ("minecraft:sand", {}),
    ("minecraft:gravel", {}),
    ("minecraft:andesite", {}),
    ("minecraft:snow_block", {}),
    ("minecraft:podzol", {}),
    ("minecraft:moss_block", {}),
    ("minecraft:water", {}),
    ("minecraft:oak_log", {}),
    ("minecraft:oak_leaves", {"distance": "1", "persistent": "true", "waterlogged": "false"}),
    ("minecraft:poppy", {}),
    ("minecraft:dandelion", {}),
    ("minecraft:cornflower", {}),
    ("minecraft:oxeye_daisy", {}),
    ("minecraft:short_grass", {}),
    ("minecraft:white_concrete", {}),
    ("minecraft:gold_block", {}),
    ("minecraft:diamond_block", {}),
    ("minecraft:emerald_block", {}),
    ("minecraft:stone_bricks", {}),
]
_ID = {nome.split(":")[1]: i for i, (nome, _) in enumerate(BLOCOS)}
AR, BEDROCK, PEDRA, TERRA, AGUA, TRONCO, FOLHAS = (
    _ID["air"], _ID["bedrock"], _ID["stone"], _ID["dirt"], _ID["water"], _ID["oak_log"], _ID["oak_leaves"])
PLANTAS = [_ID["poppy"], _ID["dandelion"], _ID["cornflower"], _ID["oxeye_daisy"],
           _ID["short_grass"], _ID["short_grass"], _ID["short_grass"]]
_PLANTAS_SET = set(PLANTAS)

# código de superfície -> (bloco do topo, bloco das 3 camadas abaixo)
TOPO_SUB = {
    C.GRAMA: ("grass_block", "dirt"), C.FLORES: ("grass_block", "dirt"),
    C.ARVORE: ("grass_block", "dirt"), C.AREIA: ("sand", "sand"),
    C.PEDRA: ("stone", "stone"), C.ANDESITO: ("andesite", "stone"),
    C.CASCALHO: ("gravel", "stone"), C.NEVE: ("snow_block", "stone"),
    C.PODZOL: ("podzol", "dirt"), C.MUSGO: ("moss_block", "dirt"),
    C.CURVA: ("white_concrete", "dirt"), C.MARCA_MAX: ("gold_block", "stone"),
    C.MARCA_MIN: ("diamond_block", "stone"), C.MARCA_SELA: ("emerald_block", "stone"),
    C.BORDA: ("stone_bricks", "stone_bricks"),
}
_TOPO = np.zeros(15, dtype=np.uint16)
_SUB = np.zeros(15, dtype=np.uint16)
for _cod, (_t, _s) in TOPO_SUB.items():
    _TOPO[_cod], _SUB[_cod] = _ID[_t], _ID[_s]


def montar_blocos(t: C.Terreno, semente: int = 7) -> np.ndarray:
    """Matriz 3D [y, z, x] com o id de cada bloco, a partir de Y = -64."""
    n = t.Y.shape[0]
    Y = t.Y
    topo = int(max(Y.max(), t.nivel_agua.max())) + 10
    altura = min(384, ((topo - Y_MIN_MUNDO + 1 + 15) // 16) * 16)
    yy = (np.arange(altura) + Y_MIN_MUNDO)[:, None, None]
    Yb = Y[None, :, :]
    topo_id = _TOPO[t.superficie][None]
    sub_id = _SUB[t.superficie][None]

    b = np.zeros((altura, n, n), dtype=np.uint16)
    b[np.broadcast_to(yy <= Yb, b.shape)] = PEDRA
    b = np.where((yy < Yb) & (yy >= Yb - 3), sub_id, b)
    b = np.where(yy == Yb, topo_id, b)
    b = np.where((yy > Yb) & (yy <= t.nivel_agua[None]), AGUA, b).astype(np.uint16)
    b[0] = BEDROCK

    rng = np.random.default_rng(semente)
    # flores e plantas sobre a grama ensolarada
    for z, x in np.argwhere(t.flores & ~t.agua):
        b[Y[z, x] + 1 - Y_MIN_MUNDO, z, x] = PLANTAS[rng.integers(len(PLANTAS))]
    # árvores (carvalho simples)
    for z, x in t.arvores:
        y0 = Y[z, x] + 1 - Y_MIN_MUNDO
        alt = int(rng.integers(4, 6))
        for dy, raio in ((alt - 2, 2), (alt - 1, 2), (alt, 1), (alt + 1, 1)):
            for dz in range(-raio, raio + 1):
                for dx in range(-raio, raio + 1):
                    if raio == 2 and abs(dz) == 2 and abs(dx) == 2:
                        continue
                    if raio == 1 and dy == alt + 1 and abs(dz) + abs(dx) == 2:
                        continue
                    zz, xx, yy_ = z + dz, x + dx, y0 + dy
                    if 0 <= zz < n and 0 <= xx < n and yy_ < altura and b[yy_, zz, xx] == AR:
                        b[yy_, zz, xx] = FOLHAS
        b[y0:y0 + alt, z, x] = TRONCO
    return b


# ============================================================
# CHUNKS E ARQUIVO DE REGIÃO (.mca)
# ============================================================
_PALETA_LEGADO = [
    {"Name": _str(nome), **({"Properties": (TAG_COMPOUND, {k: _str(v) for k, v in p.items()})}
                            if p else {})}
    for nome, p in BLOCOS
]


def _paleta_nbt(unicos: np.ndarray, formato_26: bool) -> tuple[int, tuple]:
    """Monta a tag palette no formato exato da versão do mundo."""
    if not formato_26:
        return (TAG_LIST, (TAG_COMPOUND, [_PALETA_LEGADO[int(i)] for i in unicos]))
    tem_props = any(bool(BLOCOS[int(i)][1]) for i in unicos)
    if not tem_props:
        return (TAG_LIST, (TAG_STRING, [BLOCOS[int(i)][0] for i in unicos]))
    itens = []
    for i in unicos:
        nome, props = BLOCOS[int(i)]
        if props:
            itens.append({"id": _str(nome),
                          "properties": (TAG_COMPOUND, {k: _str(v) for k, v in props.items()})})
        else:
            itens.append({"": _str(nome)})
    return (TAG_LIST, (TAG_COMPOUND, itens))


def _empacotar(indices: np.ndarray, bits: int) -> np.ndarray:
    """Empacota índices em longs (formato 1.16+: sem cruzar longs)."""
    por_long = 64 // bits
    n_longs = -(-indices.size // por_long)
    buf = np.zeros(n_longs * por_long, dtype=np.uint64)
    buf[:indices.size] = indices
    buf = buf.reshape(n_longs, por_long)
    desloc = np.arange(por_long, dtype=np.uint64) * np.uint64(bits)
    return np.bitwise_or.reduce(buf << desloc, axis=1).view(np.int64)


def _altura_topo(sub: np.ndarray, mascara: np.ndarray) -> np.ndarray:
    """Para cada (z, x) de um chunk 16x16, devolve y_max + 1 (0 se vazio)."""
    h = sub.shape[0]
    rev = mascara[::-1]
    tem = rev.any(axis=0)
    idx = rev.argmax(axis=0)
    return np.where(tem, h - idx, 0).astype(np.uint64).ravel()


def _heightmaps_chunk(sub: np.ndarray) -> dict:
    """Calcula os 4 heightmaps (9 bits por coluna -> 37 longs)."""
    nao_ar = sub != AR
    eh_planta = np.isin(sub, PLANTAS)
    bloqueia = nao_ar & ~eh_planta
    sem_folhas = bloqueia & (sub != FOLHAS)
    fundo = bloqueia & (sub != AGUA)
    return {
        "WORLD_SURFACE": (TAG_LONG_ARRAY, _empacotar(_altura_topo(sub, nao_ar), 9)),
        "MOTION_BLOCKING": (TAG_LONG_ARRAY, _empacotar(_altura_topo(sub, bloqueia), 9)),
        "MOTION_BLOCKING_NO_LEAVES": (TAG_LONG_ARRAY, _empacotar(_altura_topo(sub, sem_folhas), 9)),
        "OCEAN_FLOOR": (TAG_LONG_ARRAY, _empacotar(_altura_topo(sub, fundo), 9)),
    }


def _nbt_chunk(blocos: np.ndarray, cx: int, cz: int,
               data_version: int, formato_26: bool) -> bytes:
    secoes = []
    altura = blocos.shape[0]
    sub = blocos[:, cz * 16:cz * 16 + 16, cx * 16:cx * 16 + 16]
    for sy in SECOES:
        y0 = (sy * 16) - Y_MIN_MUNDO
        if y0 + 16 <= altura:
            sec = sub[y0:y0 + 16]
            unicos, inv = np.unique(sec.ravel(), return_inverse=True)
        else:
            unicos, inv = np.array([AR]), None
        estados = {"palette": _paleta_nbt(unicos, formato_26)}
        if len(unicos) > 1:
            bits = max(4, int(len(unicos) - 1).bit_length())
            estados["data"] = (TAG_LONG_ARRAY, _empacotar(inv.astype(np.uint64), bits))
        secoes.append({
            "Y": _byte(sy),
            "block_states": (TAG_COMPOUND, estados),
            "biomes": (TAG_COMPOUND, {"palette": (TAG_LIST, (TAG_STRING, ["minecraft:plains"]))}),
        })
    raiz = {
        "DataVersion": _int(data_version if formato_26 else DATA_VERSION_121),
        "xPos": _int(cx), "zPos": _int(cz), "yPos": _int(SECOES[0]),
        "status": _str("minecraft:full"),
        "LastUpdate": _long(0), "InhabitedTime": _long(0),
        "isLightOn": _byte(0),            # força o jogo a recalcular a luz
        "Heightmaps": (TAG_COMPOUND, _heightmaps_chunk(sub)),
        "sections": (TAG_LIST, (TAG_COMPOUND, secoes)),
        "block_entities": (TAG_LIST, (TAG_END, [])),
        "block_ticks": (TAG_LIST, (TAG_END, [])),
        "fluid_ticks": (TAG_LIST, (TAG_END, [])),
        "structures": (TAG_COMPOUND, {"References": (TAG_COMPOUND, {}),
                                      "starts": (TAG_COMPOUND, {})}),
    }
    return escrever_nbt(raiz)


def ler_regiao(caminho: Path) -> dict[int, tuple[int, bytes]]:
    """Retorna {índice: (timestamp, bytes do chunk com cabeçalho)}."""
    if not caminho.exists():
        return {}
    dados = caminho.read_bytes()
    if len(dados) < 8192:
        return {}
    chunks = {}
    for i in range(1024):
        ent = dados[4 * i:4 * i + 4]
        off, cnt = int.from_bytes(ent[:3], "big"), ent[3]
        if off == 0 or cnt == 0:
            continue
        ts = struct.unpack(">I", dados[4096 + 4 * i:4096 + 4 * i + 4])[0]
        ini = off * 4096
        tam = struct.unpack(">I", dados[ini:ini + 4])[0]
        chunks[i] = (ts, dados[ini:ini + 4 + tam])
    return chunks


def escrever_regiao(caminho: Path, novos: dict[int, bytes]) -> None:
    """Mescla os chunks novos (NBT sem compressão) com os existentes."""
    chunks = ler_regiao(caminho)
    agora = int(time.time())
    for i, nbt in novos.items():
        comp = zlib.compress(nbt, 6)
        chunks[i] = (agora, struct.pack(">I", len(comp) + 1) + b"\x02" + comp)
    cab_off = bytearray(4096)
    cab_ts = bytearray(4096)
    corpo = bytearray()
    setor = 2
    for i in sorted(chunks):
        ts, bruto = chunks[i]
        n_set = -(-len(bruto) // 4096)
        if n_set > 255:
            raise ValueError("Chunk grande demais para o formato de região.")
        cab_off[4 * i:4 * i + 4] = setor.to_bytes(3, "big") + bytes([n_set])
        cab_ts[4 * i:4 * i + 4] = struct.pack(">I", ts)
        corpo += bruto + b"\x00" * (n_set * 4096 - len(bruto))
        setor += n_set
    tmp = caminho.with_suffix(".mca.tmp")
    tmp.write_bytes(bytes(cab_off) + bytes(cab_ts) + bytes(corpo))
    os.replace(tmp, caminho)


# ============================================================
# MUNDO: localização, verificação e escrita
# ============================================================
def pasta_minecraft() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / ".minecraft"


def listar_mundos() -> list[str]:
    saves = pasta_minecraft() / "saves"
    if not saves.exists():
        return []
    return sorted((p.name for p in saves.iterdir() if (p / "level.dat").exists()),
                  key=lambda nome: -(saves / nome / "level.dat").stat().st_mtime)


def mundo_em_uso(pasta: Path) -> bool:
    """O Minecraft trava o session.lock enquanto o mundo está aberto."""
    lock = pasta / "session.lock"
    if not lock.exists():
        return False
    try:
        with open(lock, "r+b") as f:
            f.read(1)
        return False
    except OSError:
        return True


def _base_overworld(pasta: Path) -> tuple[Path, bool]:
    """Devolve (pasta do overworld, usa_layout_26)."""
    novo = pasta / "dimensions" / "minecraft" / "overworld"
    if novo.exists():
        return novo, True
    return pasta, False


def _simplificar(v):
    if isinstance(v, dict):
        return {k: _simplificar(x[1]) for k, x in v.items()}
    if isinstance(v, tuple):
        return [_simplificar(x) for x in v[1]]
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, bytes):
        return list(v)
    return v


def info_mundo(pasta: Path) -> dict:
    _, raiz = ler_nbt(gzip.decompress((pasta / "level.dat").read_bytes()))
    data = raiz["Data"][1]
    versao = data.get("Version", (0, {}))[1].get("Name", (0, "?"))[1]
    dv = data.get("DataVersion", (0, 0))[1]
    _, layout_26 = _base_overworld(pasta)

    # No Minecraft 26.x, WorldGenSettings fica em data/minecraft/world_gen_settings.dat
    wgs_arq = pasta / "data" / "minecraft" / "world_gen_settings.dat"
    if wgs_arq.exists():
        _, wgs = ler_nbt(gzip.decompress(wgs_arq.read_bytes()))
        gen = json.dumps(_simplificar(wgs))
    else:
        gen = json.dumps(_simplificar(data.get("WorldGenSettings", (0, {}))[1]))

    return {
        "data_version": dv,
        "versao": versao,
        "nome": data.get("LevelName", (0, pasta.name))[1],
        "superplano": "minecraft:flat" in gen,
        "layout_26": layout_26 or dv >= 4700,
    }


def formato_datapack(versao: str) -> int:
    """Lê o pack_format de dados direto do .jar da versão instalada."""
    jar = pasta_minecraft() / "versions" / versao / f"{versao}.jar"
    try:
        with zipfile.ZipFile(jar) as z:
            info = json.loads(z.read("version.json"))
        pv = info["pack_version"]
        return int(pv["data_major"] if isinstance(pv, dict) and "data_major" in pv
                   else pv["data"] if isinstance(pv, dict) else pv)
    except Exception:
        return 129


def _posicionar_jogador(pasta: Path, pos: tuple[float, float, float]) -> None:
    """Coloca o jogador voando acima do terreno (suporta layout 26.x e clássico)."""
    def ajustar(comp: dict):
        if "Pos" in comp:
            comp["Pos"] = (TAG_LIST, (TAG_DOUBLE, [float(c) for c in pos]))
        if "Rotation" in comp:
            comp["Rotation"] = (TAG_LIST, (TAG_FLOAT, [0.0, 35.0]))
        if "Motion" in comp:
            comp["Motion"] = (TAG_LIST, (TAG_DOUBLE, [0.0, 0.0, 0.0]))
        if "abilities" in comp and isinstance(comp["abilities"][1], dict):
            comp["abilities"][1]["flying"] = _byte(1)
            comp["abilities"][1]["mayfly"] = _byte(1)

    ld = pasta / "level.dat"
    _, raiz = ler_nbt(gzip.decompress(ld.read_bytes()))
    if "Player" in raiz["Data"][1]:
        ajustar(raiz["Data"][1]["Player"][1])
        ld.write_bytes(gzip.compress(escrever_nbt(raiz)))

    for pd in (pasta / "players" / "data", pasta / "playerdata"):
        if not pd.exists():
            continue
        for arq in pd.glob("*.dat"):
            try:
                _, r = ler_nbt(gzip.decompress(arq.read_bytes()))
                ajustar(r)
                arq.write_bytes(gzip.compress(escrever_nbt(r)))
            except Exception:
                pass


def _backup_uma_vez(arq: Path) -> None:
    bkp = arq.with_name(arq.name + ".antes_calculo2")
    if arq.exists() and not bkp.exists():
        shutil.copy2(arq, bkp)


# ============================================================
# DATAPACK DO TOUR (comandos para visitar os pontos críticos)
# ============================================================
def _tellraw(*partes) -> str:
    return "tellraw @s " + json.dumps(list(partes) if len(partes) > 1 else partes[0],
                                      ensure_ascii=False)


def _fmt(v: float) -> str:
    return f"{v:+.3f}".replace(".", ",")


def escrever_datapack(pasta: Path, t: C.Terreno, versao: str) -> None:
    dp = pasta / "datapacks" / "calculo2_tour"
    if dp.exists():
        shutil.rmtree(dp)
    fn = dp / "data" / "calculo2" / "function"
    fn.mkdir(parents=True)
    fmt = formato_datapack(versao)
    pack_meta = {"description": "Cálculo 2 — tour pelos pontos críticos"}
    if fmt >= 88:
        pack_meta["min_format"] = [fmt, 0]
        pack_meta["max_format"] = [fmt + 100, 0]
    else:
        pack_meta["pack_format"] = fmt
    (dp / "pack.mcmeta").write_text(json.dumps({"pack": pack_meta}, ensure_ascii=False, indent=2),
                                    encoding="utf-8")

    p = C.PRESETS[t.preset]
    n = t.Y.shape[0]
    cx = n // 2
    topo = int(t.Y_visual.max())
    inicio = [
        "gamemode creative @s",
        f"tp @s {cx} {topo + 30} -40 0 35",
        _tellraw({"text": "=== Cálculo 2 no Minecraft ===", "color": "gold", "bold": True}),
        _tellraw({"text": f"Preset: {t.preset}   a={t.a:g}  fx={t.fx:g}  fz={t.fz:g}", "color": "yellow"}),
        _tellraw({"text": p["formula"], "color": "white"}),
        _tellraw({"text": f"Escala: 12,8 blocos por unidade em x,z | {t.escala_v:.2f} blocos por unidade de h"
                  .replace(".", ","), "color": "gray"}),
        _tellraw({"text": "Pedra/andesito: inclinação ≥ 1,0 / 0,7 | Água: mínimos locais | "
                          "Flores: N·L alto | Musgo/podzol/neve: N·L baixo", "color": "gray"}),
        "function calculo2:pontos",
    ]
    (fn / "inicio.mcfunction").write_text("\n".join(inicio) + "\n", encoding="utf-8")

    cores = {"max": "gold", "min": "aqua", "sela": "green", "degenerado": "gray"}
    lista = [_tellraw({"text": f"Pontos críticos (∇h = 0): {len(t.pontos)}", "color": "gold"})]
    if not t.pontos:
        lista.append(_tellraw({"text": "Nenhum ponto crítico no interior do domínio.", "color": "gray"}))
    for i, q in enumerate(t.pontos, 1):
        cmd = f"/function calculo2:ponto_{i}"
        lista.append(_tellraw(
            {"text": f" [{i}] ", "color": "white"},
            {"text": f"{q.nome}", "color": cores[q.tipo]},
            {"text": f"  bloco ({q.bx}, {q.by}, {q.bz})  ", "color": "gray"},
            {"text": "[clique para ir]", "color": "aqua", "underlined": True,
             "click_event": {"action": "run_command", "command": cmd}},
            {"text": f"  ou {cmd}", "color": "dark_gray"},
        ))
        y_vis = int(t.Y_visual[q.bz, q.bx])
        linhas = [
            f"tp @s {q.bx + 0.5} {y_vis + 12} {q.bz - 10 + 0.5} 0 50",
            _tellraw({"text": f"Ponto {i}: {q.nome}", "color": cores[q.tipo], "bold": True}),
            _tellraw({"text": f"(x, z) = ({q.x:.3f}; {q.z:.3f})   h = {q.h:.3f}   bloco ({q.bx}, {q.by}, {q.bz})"
                      .replace(".", ","), "color": "white"}),
            _tellraw({"text": f"∂h/∂x = ∂h/∂z = 0   |   h_xx = {_fmt(q.hxx)}   h_zz = {_fmt(q.hzz)}   "
                              f"h_xz = {_fmt(q.hxz)}", "color": "gray"}),
            _tellraw({"text": f"D = h_xx·h_zz − h_xz² = {_fmt(q.D)}  →  " + {
                "max": "D > 0 e h_xx < 0: MÁXIMO local (bloco de ouro)",
                "min": "D > 0 e h_xx > 0: MÍNIMO local (diamante no fundo do lago)",
                "sela": "D < 0: PONTO DE SELA (bloco de esmeralda)",
                "degenerado": "D = 0: teste inconclusivo"}[q.tipo], "color": "yellow"}),
        ]
        (fn / f"ponto_{i}.mcfunction").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    (fn / "pontos.mcfunction").write_text("\n".join(lista) + "\n", encoding="utf-8")


# ============================================================
# FUNÇÃO PRINCIPAL
# ============================================================
def exportar_mundo(pasta_mundo: str | Path, t: C.Terreno, progresso=None) -> dict:
    pasta = Path(pasta_mundo)
    if not (pasta / "level.dat").exists():
        raise FileNotFoundError(f"'{pasta}' não parece ser um mundo do Minecraft (sem level.dat).")
    if mundo_em_uso(pasta):
        raise RuntimeError("O mundo está aberto no Minecraft. Saia do mundo (ou feche o jogo) e tente de novo.")
    info = info_mundo(pasta)
    if info["data_version"] and info["data_version"] < 2860:
        raise RuntimeError(f"Versão do mundo muito antiga ({info['versao']}). Use 1.18 ou mais recente.")

    def avisar(txt):
        if progresso:
            progresso(txt)

    avisar("Montando blocos…")
    blocos = montar_blocos(t)

    overworld, _ = _base_overworld(pasta)
    regiao = overworld / "region"
    regiao.mkdir(parents=True, exist_ok=True)
    arq = regiao / "r.0.0.mca"
    _backup_uma_vez(arq)
    _backup_uma_vez(pasta / "level.dat")

    n_chunks = t.Y.shape[0] // 16
    novos = {}
    dv = info["data_version"] or DATA_VERSION_121
    f26 = info["layout_26"]
    for cz in range(n_chunks):
        avisar(f"Gerando chunks… {cz * n_chunks}/{n_chunks ** 2}")
        for cx in range(n_chunks):
            novos[(cx & 31) + (cz & 31) * 32] = _nbt_chunk(blocos, cx, cz, dv, f26)
    avisar("Gravando região…")
    escrever_regiao(arq, novos)

    # Remove entidades/POI antigos dessa região (ex.: aldeões e vilas na área 0..255)
    for sub in ("entities", "poi"):
        velho = overworld / sub / "r.0.0.mca"
        if velho.exists():
            _backup_uma_vez(velho)
            velho.unlink()

    n = t.Y.shape[0]
    topo = int(t.Y_visual.max())
    _posicionar_jogador(pasta, (n / 2 + 0.5, topo + 30, -40.5))
    escrever_datapack(pasta, t, info["versao"])
    avisar("Pronto!")
    return {"mundo": info["nome"], "versao": info["versao"], "superplano": info["superplano"],
            "chunks": len(novos), "pontos": len(t.pontos), "pasta": str(pasta)}
