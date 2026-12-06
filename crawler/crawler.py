"""
Portal de Editais — ICT FINNTI

Fontes ativas:
  • Obs. Sebrae    https://observatorio.sebraestartups.com.br/pt-br/oportunidades
  • FINEP (API)    https://www.finep.gov.br/o/c/chamadapublicas
  • CNPq (abertas) https://www.gov.br/cnpq/pt-br/chamadas/abertas-para-submissao
  • CNPq (analise) https://www.gov.br/cnpq/pt-br/chamadas/analise-em-andamento
  • CAPES          https://www.gov.br/capes/pt-br/assuntos/editais-e-resultados-capes
  • FAPEMAT_OPEN   https://www.fapemat.mt.gov.br/pt/editais_1?categoryId=73983336
  • FAPEMAT_CLOSE  https://www.fapemat.mt.gov.br/pt/editais_1?categoryId=74159832
  • Capta          https://capta.org.br/fontes-de-financiamento/oportunidades/
  • Petrobras      https://conexoes-inovacao.petrobras.com.br/s/sitemap-desafio__c-weekly.xml
  • BNDES          https://agenciadenoticias.bndes.gov.br/?s=chamada+publica
"""

import requests
from bs4 import BeautifulSoup
import json, os, re, time, logging, hashlib, sys, warnings
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict, field
from urllib.parse import urljoin, quote, unquote
from urllib3.exceptions import InsecureRequestWarning

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR   = os.path.normpath(os.path.join(BASE_DIR, ".."))
OUTPUT_DIR = os.path.join(ROOT_DIR, "data")
PORTAL_DATA_DIR = os.path.join(ROOT_DIR, "portal", "data")
LOG_FILE   = os.path.join(ROOT_DIR, "logs", "crawler_finnti.log")
DATA_FILE  = os.path.join(OUTPUT_DIR, "editais.json")
META_FILE  = os.path.join(OUTPUT_DIR, "meta.json")

os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# Areas tematicas — ICT FINNTI (pesquisa, inovacao e desenvolvimento)
AREA_MAP = {
    "Ciencias da Saude": [
        "saude", "enfermagem", "farmacia", "bem-estar", "fisioterapia", "odontologia",
        "sus", "farmaceutico", "vacina", "biomedic", "clinica", "medico", "hospital",
    ],
    "Tecnologia e Inovacao Digital": [
        "tecnologia", "digital", "software", "programacao", "inteligencia artificial",
        " ia ", "dados", " ti ", "cyber", "iot", "robotica", "gpu", "cloud",
        "computacao", "semiconductor", "tic", "inovacao",
    ],
    "Engenharia e Industria": [
        "industria", "manufatura", "mineracao", "mineral", "defesa", "logistica",
        "mobilidade", "aeroespacial", "quimic", "engenharia", "automacao",
    ],
    "Meio Ambiente e Bioeconomia": [
        "sustentabilidade", "meio ambiente", "clima", "energia renovavel", "carbono",
        "bioeconomia", "agua", "saneamento", "biogas", "circularidade", "amazonia",
        "biodiversidade", "ambiental",
    ],
    "Energia e Infraestrutura": [
        "energia", "eletrica", "petroleo", "gas", "infraestrutura", "transicao energetica",
        "combustivel", "nuclear",
    ],
    "Educacao e Formacao": [
        "educacao", "ensino", "capacitacao", "formacao", "curriculo", "docente",
        "professor", "pedagog", "licenciatura", "pos-graduacao", "mestrado",
        "doutorado", "bolsa de estudo", "escola",
    ],
    "Ciencias Humanas e Sociais": [
        "humanas", "social", "sociedade", "cultura", "direitos", "genero",
        "igualdade", "comunidade", "politicas publicas",
    ],
    "Gestao, Empreendedorismo e Negocios": [
        "gestao", "negocio", "empreendedorismo", "startup", "economia",
        "administracao", "contabilidade", "financas", "empresa", "micro",
        "pequeno negocio", "cooperativa",
    ],
    "Agricultura e Biotecnologia": [
        "agricultura", "agro", "biotecnologia", "alimentos", "foodtech",
        "pecuaria", "florest",
    ],
    "Comunicacao, Design e Criatividade": [
        "comunicacao", "arte", "midia", "marketing", "publicidade", "fotografia",
        "audiovisual", "design", "moda", "criativ",
    ],
}


def inferir_area(texto):
    t = texto.lower()
    for area, kws in AREA_MAP.items():
        if any(k in t for k in kws):
            return area
    return "Tecnologia e Inovacao Digital"


def inferir_publico(texto):
    t = texto.lower()
    if any(x in t for x in ["ict", "instituto de ciencia", "instituicao cientific", "universidade", "faculdade", "centro de pesquisa", "ies"]):
        return "ICT / Instituicao"
    if any(x in t for x in ["pesquisador", "cientista", "bolsa de produtividade", "pq ", "dt "]):
        return "Pesquisador"
    if any(x in t for x in ["docente", "professor", "curriculo", "formacao docente", "licenciatura"]):
        return "Docente / Pesquisador"
    if any(x in t for x in ["aluno", "estudante", "graduacao", "mestrand", "doutorando", "pibpg", "licenciand", "pos-graduand"]):
        return "Estudante / Pos-graduando"
    if any(x in t for x in ["startup", "empreendedor"]):
        return "Startup"
    if any(x in t for x in ["empresa", "cnpj", "micro", "pequeno negocio", "industria"]):
        return "Empresa"
    return "Todos"


@dataclass
class Edital:
    id: str
    titulo: str
    resumo: str
    orgao_financiador: str
    area: str
    publico_alvo: str
    prazo_inscricao: str
    status: str
    valor: str
    nivel: str
    link: str
    fonte: str
    data_coleta: str
    palavras_chave: list = field(default_factory=list)
    tags: list = field(default_factory=list)


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
}


def safe_get(url, timeout=20, verify=True, accept=None):
    headers = dict(HEADERS)
    if accept:
        headers["Accept"] = accept
    for i in range(3):
        try:
            with warnings.catch_warnings():
                if not verify:
                    warnings.simplefilter("ignore", InsecureRequestWarning)
                r = requests.get(url, headers=headers, timeout=timeout, verify=verify)
            r.raise_for_status()
            return r
        except Exception as e:
            log.warning(f"Tentativa {i+1}/3 falhou [{url}]: {e}")
            time.sleep(2 ** i)
    return None


def gerar_id(titulo, orgao):
    return hashlib.md5(f"{titulo}|{orgao}".encode()).hexdigest()[:12]


def inferir_status(prazo_str):
    try:
        prazo = datetime.strptime(prazo_str[:10], "%Y-%m-%d").date()
        hoje = datetime.now().date()
        if prazo < hoje:
            return "encerrado"
        if (prazo - hoje).days <= 10:
            return "encerrando"
        return "aberto"
    except Exception:
        return "aberto"


def extrair_valor(texto):
    for p in [r"R\$\s?[\d.,]+(?:\s?(?:mil|milhoes?))?", r"EUR\s?[\d.,]+", r"USD\s?[\d.,]+"]:
        m = re.search(p, texto, re.IGNORECASE)
        if m:
            return m.group(0).strip()
    return "Consultar edital"


def extrair_prazo(texto):
    for p in [r"\b(\d{2})[/\-](\d{2})[/\-](\d{4})\b", r"\b(\d{4})[/\-](\d{2})[/\-](\d{2})\b"]:
        m = re.search(p, texto)
        if m:
            g = m.groups()
            try:
                if len(g[0]) == 4:
                    return f"{g[0]}-{g[1]}-{g[2]}"
                return f"{g[2]}-{g[1]}-{g[0]}"
            except Exception:
                pass
    return (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")


def _iso_date(value):
    if not value:
        return None
    if isinstance(value, str):
        return value[:10]
    return None


def montar(titulo, resumo, orgao, link, fonte, nivel="federal", valor=None, prazo=None, kws=None, tags=None, status=None):
    texto = titulo + " " + resumo
    prazo = prazo or extrair_prazo(texto)
    return Edital(
        id=gerar_id(titulo, orgao),
        titulo=titulo,
        resumo=resumo,
        orgao_financiador=orgao,
        area=inferir_area(texto),
        publico_alvo=inferir_publico(texto),
        prazo_inscricao=prazo,
        status=status or inferir_status(prazo),
        valor=valor or extrair_valor(texto),
        nivel=nivel,
        link=link,
        fonte=fonte,
        data_coleta=datetime.now().isoformat(),
        palavras_chave=kws or [],
        tags=tags or [],
    )


# ── COLETORES ──────────────────────────────────────────────────────────────


def coletar_observatorio_sebrae():
    editais = []
    url = "https://observatorio.sebraestartups.com.br/pt-br/oportunidades"
    resp = safe_get(url)
    if not resp:
        log.warning("Obs. Sebrae: sem resposta")
        return editais

    soup = BeautifulSoup(resp.text, "html.parser")
    for a in soup.find_all("a", string=re.compile(r"ler mais", re.I)):
        href = a.get("href", "").strip()
        if not href or href.startswith("#"):
            continue

        card = None
        node = a.parent
        for _ in range(8):
            node = node.parent if node else None
            if node is None:
                break
            if node.find(["h2", "h3", "h4", "strong"]):
                card = node
                break
        if not card:
            continue
        h = card.find(["h2", "h3", "h4", "strong"])
        titulo = h.get_text(strip=True) if h else ""
        if len(titulo) < 10:
            continue
        texto = card.get_text(" ", strip=True)
        host = href.split("/")[2] if href.startswith("http") else "—"
        editais.append(montar(
            titulo=titulo,
            resumo=texto[:300].strip(),
            orgao="Observatório Sebrae / " + host,
            link=href,
            fonte="Obs. Sebrae",
            nivel="federal",
            prazo=extrair_prazo(texto),
            kws=["Sebrae", "inovacao"],
            tags=["Sebrae", "edital"],
        ))

    log.info(f"Obs. Sebrae: {len(editais)} editais")
    return editais


def coletar_finep():
    """Coleta todas as chamadas via API Liferay Objects da FINEP."""
    editais = []
    base = "https://www.finep.gov.br/o/c/chamadapublicas"
    page, page_size = 1, 250
    items = []

    while True:
        url = f"{base}?sort=dataDePublicacao:desc&page={page}&pageSize={page_size}"
        resp = safe_get(url, timeout=40, accept="application/json")
        if not resp:
            break
        try:
            data = resp.json()
        except Exception as e:
            log.error(f"FINEP: JSON invalido na pagina {page}: {e}")
            break
        batch = data.get("items") or []
        total = data.get("totalCount", 0)
        items.extend(batch)
        log.info(f"FINEP: pagina {page} (+{len(batch)}, acumulado {len(items)}/{total})")
        if not batch or len(items) >= total:
            break
        page += 1

    for it in items:
        titulo = (it.get("titulo") or "").strip()
        if len(titulo) < 8:
            continue
        resumo = (it.get("descricaoRawText") or "").strip()
        if not resumo:
            desc = it.get("descricao") or ""
            resumo = BeautifulSoup(str(desc), "html.parser").get_text(" ", strip=True)
        resumo = resumo[:300] if resumo else "Chamada publica FINEP."

        sit = it.get("situacao") or {}
        sit_key = (sit.get("key") or "").lower()
        sit_name = (sit.get("name") or "").lower()
        if sit_key in ("encerrada", "encerrado") or "encerrad" in sit_name:
            status = "encerrado"
        elif sit_key in ("aberta", "aberto") or "abert" in sit_name:
            status = None  # inferir pelo prazo
        else:
            status = None

        prazo = (
            _iso_date(it.get("prazoProposto"))
            or _iso_date(it.get("vigenciaFim"))
            or extrair_prazo(titulo + " " + resumo)
        )
        if status is None:
            status = inferir_status(prazo)

        pubs = it.get("publicoAlvo") or []
        pub_parts = []
        for p in pubs:
            if isinstance(p, dict):
                pub_parts.append(p.get("name") or p.get("key") or "")
            elif p is not None:
                pub_parts.append(str(p))
        pub_txt = " ".join(x for x in pub_parts if x)

        temas = []
        raw_temas = it.get("tema") if isinstance(it.get("tema"), list) else []
        for t in raw_temas:
            if isinstance(t, dict):
                nome = t.get("name") or t.get("key")
                if nome:
                    temas.append(str(nome))
            elif t:
                temas.append(str(t))
        if it.get("temaPrincipal"):
            tp = it["temaPrincipal"]
            nome = tp.get("name") if isinstance(tp, dict) else str(tp)
            if nome:
                temas.append(str(nome))

        texto_area = " ".join(x for x in [titulo, resumo, pub_txt, " ".join(temas)] if x)
        link = f"https://www.finep.gov.br/oportunidades?search={quote(titulo[:80])}"

        publico = inferir_publico(texto_area + " " + pub_txt)
        if any(isinstance(p, dict) and (p.get("key") or "").lower() == "ict" for p in pubs):
            publico = "ICT / Instituicao"

        tags = ["FINEP", "subvencao", "pesquisa"] + [t for t in temas if t][:3]

        editais.append(Edital(
            id=gerar_id(titulo, "FINEP"),
            titulo=titulo,
            resumo=resumo,
            orgao_financiador="FINEP – Financiadora de Estudos e Projetos",
            area=inferir_area(texto_area),
            publico_alvo=publico,
            prazo_inscricao=prazo,
            status=status,
            valor=extrair_valor(resumo) if resumo else "Consultar edital",
            nivel="federal",
            link=link,
            fonte="FINEP",
            data_coleta=datetime.now().isoformat(),
            palavras_chave=["FINEP", "inovacao"],
            tags=tags,
        ))

    log.info(f"FINEP: {len(editais)} editais")
    return editais


def _extrair_itens_plone(soup, limite=None):
    items = soup.select("article, .tileItem, li.navTreeItem, div.summary")
    if limite:
        items = items[:limite]
    if items:
        return [("item", i) for i in items]
    content = (
        soup.find(id=re.compile(r"content-core|portal-column-content|content", re.I))
        or soup
    )
    results = []
    headings = content.find_all(["h2", "h3"])
    if limite:
        headings = headings[:limite]
    for h in headings:
        a = h.find("a", href=True)
        if a:
            results.append(("heading", h))
    return results


def _coletar_cnpq_pagina(url, label):
    editais = []
    resp = safe_get(url)
    if not resp:
        return editais
    soup = BeautifulSoup(resp.text, "html.parser")
    vistos = set()
    for tipo, item in _extrair_itens_plone(soup):
        if tipo == "heading":
            a_tag = item.find("a", href=True)
            titulo = a_tag.get_text(strip=True) if a_tag else item.get_text(strip=True)
            href = urljoin(url, a_tag["href"]) if a_tag else url
            sib = item.find_next_sibling()
            texto = sib.get_text(" ", strip=True) if sib else titulo
        else:
            h = item.find(["h2", "h3", "h4", "a"])
            if not h:
                continue
            titulo = h.get_text(strip=True)
            a_tag = item.find("a", href=True)
            href = urljoin(url, a_tag["href"]) if a_tag else url
            texto = item.get_text(" ", strip=True)
        if len(titulo) < 10 or titulo in vistos:
            continue
        vistos.add(titulo)
        editais.append(montar(
            titulo=titulo,
            resumo=texto[:300],
            orgao="CNPq – Conselho Nacional de Desenvolvimento Cientifico e Tecnologico",
            link=href,
            fonte="CNPq",
            nivel="federal",
            prazo=extrair_prazo(texto),
            kws=["CNPq", "pesquisa"],
            tags=["CNPq", "bolsa"],
        ))
    log.info(f"{label}: {len(editais)} editais")
    return editais


def coletar_cnpq():
    return _coletar_cnpq_pagina(
        "https://www.gov.br/cnpq/pt-br/chamadas/abertas-para-submissao",
        "CNPq",
    )


def coletar_cnpq_analise():
    return _coletar_cnpq_pagina(
        "https://www.gov.br/cnpq/pt-br/chamadas/analise-em-andamento",
        "CNPq_Analise",
    )


def coletar_capes():
    editais = []
    urls = [
        "https://www.gov.br/capes/pt-br/assuntos/editais-e-resultados-capes",
        "https://www.gov.br/capes/pt-br/assuntos/noticias",
    ]
    vistos = set()
    for url in urls:
        resp = safe_get(url)
        if not resp:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        content = (
            soup.find(id=re.compile(r"content-core|portal-column-content|content", re.I))
            or soup
        )
        for a in content.find_all("a", href=True):
            titulo = a.get_text(" ", strip=True)
            if len(titulo) < 12:
                continue
            href = urljoin(url, a["href"])
            blob = (titulo + " " + href).lower()
            if not any(k in blob for k in [
                "edital", "chamada", "bolsa", "selecao", "programa", "premio", "resultado",
            ]):
                continue
            # Ignora links de navegacao genericos
            if any(k in titulo.lower() for k in [
                "ir para", "acesso a informacao", "editais e resultados",
            ]):
                continue
            key = titulo.lower()
            if key in vistos:
                continue
            vistos.add(key)
            parent = a.find_parent(["li", "article", "div", "p"])
            texto = parent.get_text(" ", strip=True) if parent else titulo
            editais.append(montar(
                titulo=titulo,
                resumo=texto[:300],
                orgao="CAPES – Coordenacao de Aperfeicoamento de Pessoal de Nivel Superior",
                link=href,
                fonte="CAPES",
                nivel="federal",
                prazo=extrair_prazo(texto),
                kws=["CAPES", "bolsa"],
                tags=["CAPES", "pos-graduacao"],
            ))
    log.info(f"CAPES: {len(editais)} editais")
    return editais


def _coletar_fapemat(url, label):
    editais = []
    resp = safe_get(url)
    if not resp:
        log.warning(f"{label}: sem resposta")
        return editais
    soup = BeautifulSoup(resp.text, "html.parser")
    vistos = set()

    candidatos = soup.find_all(
        ["article", "li", "div"],
        class_=re.compile(r"edital|chamada|item|portlet|asset", re.I),
    )
    # Fallback: links cujo texto/href mencionam edital
    if len(candidatos) < 5:
        for a in soup.find_all("a", href=True):
            titulo = a.get_text(strip=True)
            href = a["href"]
            if len(titulo) < 8:
                continue
            if "edital" not in (titulo + " " + href).lower():
                continue
            parent = a.find_parent(["li", "article", "div", "tr"]) or a
            candidatos.append(parent)

    for item in candidatos:
        h = item.find(["h2", "h3", "h4", "a", "strong"]) if hasattr(item, "find") else None
        if not h:
            continue
        titulo = h.get_text(strip=True)
        if len(titulo) < 8:
            continue
        key = titulo.lower()
        if key in vistos:
            continue
        vistos.add(key)
        a_tag = item.find("a", href=True) if hasattr(item, "find") else None
        href = urljoin(url, a_tag["href"]) if a_tag else url
        texto = item.get_text(" ", strip=True) if hasattr(item, "get_text") else titulo
        editais.append(montar(
            titulo=titulo,
            resumo=texto[:300],
            orgao="FAPEMAT – Fundacao de Amparo a Pesquisa de MT",
            link=href,
            fonte="FAPEMAT",
            nivel="estadual",
            prazo=extrair_prazo(texto),
            kws=["FAPEMAT", "Mato Grosso"],
            tags=["FAPEMAT", "estadual"],
        ))
    log.info(f"{label}: {len(editais)} editais")
    return editais


def coletar_fapemat():
    return _coletar_fapemat(
        "https://www.fapemat.mt.gov.br/pt/editais_1?categoryId=73983336",
        "FAPEMAT",
    )


def coletar_fapemat_CLOSE25():
    return _coletar_fapemat(
        "https://www.fapemat.mt.gov.br/pt/editais_1?categoryId=74159832",
        "FAPEMAT_CLOSE",
    )


def coletar_capta():
    editais = []
    url = "https://capta.org.br/fontes-de-financiamento/oportunidades/"
    resp = safe_get(url)
    if not resp:
        return editais
    soup = BeautifulSoup(resp.text, "html.parser")
    for h3 in soup.find_all("h3"):
        a_tag = h3.find("a", href=True)
        if not a_tag:
            continue
        titulo = a_tag.get_text(strip=True)
        if len(titulo) < 10:
            continue
        href = a_tag["href"]
        if not href.startswith("http"):
            href = urljoin(url, href)
        partes = [titulo]
        for sib in h3.find_next_siblings():
            if sib.name == "h3":
                break
            partes.append(sib.get_text(" ", strip=True))
        texto = " ".join(partes)
        editais.append(montar(
            titulo=titulo,
            resumo=texto[:300],
            orgao="Capta",
            link=href,
            fonte="Capta",
            nivel="federal",
            prazo=extrair_prazo(texto),
            kws=["Capta", "inovacao", "educacao"],
            tags=["Capta", "tecnologia", "educacao"],
        ))
    log.info(f"CAPTA: {len(editais)} editais")
    return editais


def coletar_petrobras():
    editais = []
    sitemap_url = "https://conexoes-inovacao.petrobras.com.br/s/sitemap-desafio__c-weekly.xml"
    resp = safe_get(sitemap_url, verify=False)
    if not resp:
        log.warning("Petrobras: sem resposta no sitemap")
        return editais

    entries = re.findall(
        r"<loc>(.+?)</loc>.*?<lastmod>(.+?)</lastmod>", resp.text, re.DOTALL
    )
    cutoff = datetime.now() - timedelta(days=90)
    for loc, lastmod in entries:
        try:
            mod_date = datetime.fromisoformat(lastmod.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            mod_date = datetime.now()
        if mod_date < cutoff:
            continue

        partes = loc.rstrip("/").split("/")
        slug = partes[-1].split("?")[0] if "?" in partes[-1] else partes[-1]
        titulo = unquote(slug).replace("-", " ").strip().title()
        if len(titulo) < 8:
            continue

        link = loc if "language=pt_BR" in loc else loc.split("?")[0] + "?language=pt_BR"
        editais.append(montar(
            titulo=titulo,
            resumo=f"Desafio aberto de inovação Petrobras. Atualizado em {lastmod[:10]}.",
            orgao="Petrobras – Conexões para Inovação",
            link=link,
            fonte="Petrobras",
            nivel="federal",
            prazo=lastmod[:10],
            kws=["Petrobras", "inovacao", "desafio"],
            tags=["Petrobras", "energia", "industria"],
        ))

    log.info(f"Petrobras: {len(editais)} desafios ativos")
    return editais


def coletar_bndes():
    editais = []
    urls = [
        "https://agenciadenoticias.bndes.gov.br/?s=chamada+publica",
        "https://agenciadenoticias.bndes.gov.br/?s=edital",
    ]
    vistos = set()
    base = "https://agenciadenoticias.bndes.gov.br"

    for url in urls:
        resp = safe_get(url)
        if not resp:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.find_all("a", class_=re.compile(r"card-main", re.I))
        if not cards:
            cards = [
                a for a in soup.find_all("a", href=True)
                if any(k in a.get_text().lower() for k in ["chamada", "edital", "selecao"])
                and len(a.get_text(strip=True)) > 20
            ]
        for card in cards:
            href = card.get("href", "").strip()
            if not href:
                continue
            h = card.find("h3", class_=re.compile(r"card--title", re.I)) if hasattr(card, "find") else None
            titulo = h.get_text(strip=True) if h else card.get_text(strip=True)
            if len(titulo) < 10:
                continue
            if not any(k in titulo.lower() for k in [
                "chamada", "edital", "selecao", "concurso", "inovacao", "programa",
            ]):
                continue
            if titulo in vistos:
                continue
            vistos.add(titulo)
            link = href if href.startswith("http") else base + href
            editais.append(montar(
                titulo=titulo,
                resumo=f"Notícia BNDES: {titulo}.",
                orgao="BNDES – Banco Nacional de Desenvolvimento Economico e Social",
                link=link,
                fonte="BNDES",
                nivel="federal",
                prazo=(datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d"),
                kws=["BNDES", "financiamento", "chamada"],
                tags=["BNDES", "credito", "inovacao"],
            ))

    log.info(f"BNDES: {len(editais)} chamadas")
    return editais


# ── MOTOR ──────────────────────────────────────────────────────────────────

COLETORES = [
    coletar_observatorio_sebrae,
    coletar_finep,
    coletar_cnpq,
    coletar_cnpq_analise,
    coletar_capes,
    coletar_fapemat,
    coletar_fapemat_CLOSE25,
    coletar_capta,
    coletar_petrobras,
    coletar_bndes,
]


def remover_duplicatas(editais):
    seen, out = set(), []
    for e in editais:
        if e.id not in seen:
            seen.add(e.id)
            out.append(e)
    return out


def executar_crawler():
    log.info("=== Iniciando coleta — Portal de Editais ICT FINNTI ===")
    todos = []
    for fn in COLETORES:
        try:
            todos.extend(fn())
        except Exception as ex:
            log.error(f"Erro em {fn.__name__}: {ex}")

    todos = remover_duplicatas(todos)

    if not todos:
        log.warning("AVISO: nenhum edital coletado. Verifique conectividade ou os seletores CSS.")

    ordem = {"aberto": 0, "encerrando": 1, "encerrado": 2}
    todos.sort(key=lambda e: (ordem.get(e.status, 9), e.prazo_inscricao))
    log.info(f"Total coletado: {len(todos)} editais")
    return todos


def salvar(editais):
    payload = [asdict(e) for e in editais]
    meta = {
        "versao": "4.0.0-ict-finnti",
        "instituicao": "ICT FINNTI",
        "ultima_atualizacao": datetime.now().isoformat(),
        "proxima_atualizacao": (datetime.now() + timedelta(days=15)).isoformat(),
        "total_editais": len(editais),
        "abertos": sum(1 for e in editais if e.status == "aberto"),
        "encerrando": sum(1 for e in editais if e.status == "encerrando"),
        "encerrados": sum(1 for e in editais if e.status == "encerrado"),
        "fontes": sorted({e.fonte for e in editais}),
    }

    for directory in (OUTPUT_DIR, PORTAL_DATA_DIR):
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, "editais.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        with open(os.path.join(directory, "meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    log.info(f"Salvo: {DATA_FILE} | {META_FILE} | {PORTAL_DATA_DIR}")


def precisa_atualizar():
    if not os.path.exists(META_FILE):
        return True
    try:
        with open(META_FILE, encoding="utf-8") as f:
            meta = json.load(f)
        ultima = datetime.fromisoformat(meta["ultima_atualizacao"])
        return (datetime.now() - ultima).days >= 15
    except Exception:
        return True


def main():
    force = "--force" in sys.argv
    demo = "--demo" in sys.argv

    if force and os.path.exists(META_FILE):
        os.remove(META_FILE)
        log.info("Cache removido — recoleta forcada.")

    if not force and not demo and not precisa_atualizar():
        try:
            with open(META_FILE, encoding="utf-8") as f:
                meta = json.load(f)
            log.info(f"Cache valido ({meta['total_editais']} editais). Proxima: {meta['proxima_atualizacao']}")
            log.info("Use --force para forcar recoleta.")
            return
        except Exception:
            pass

    editais = executar_crawler()

    if demo:
        log.info(f"[--demo] {len(editais)} editais coletados. Nada salvo.")
        for e in editais[:5]:
            print(f"  * {e.titulo[:60]} -> {e.link}")
        return

    salvar(editais)
    log.info("=== Coleta concluida ===")


if __name__ == "__main__":
    main()
