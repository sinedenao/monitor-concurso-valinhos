import html
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

URL_BASE_DIARIO_OFICIAL = "https://www.valinhos.sp.gov.br/portal/diario-oficial/"
LIMIAR_RESULTADOS = 2
NOME_CANDIDATO = os.environ.get("NOME_CANDIDATO") or "DENIS DE PAULA"

EMAIL_REMETENTE = os.environ.get("EMAIL_REMETENTE", "")
EMAIL_SENHA_APP = os.environ.get("EMAIL_SENHA_APP", "")
EMAIL_DESTINO = os.environ.get("EMAIL_DESTINO", "")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def construir_url_busca():
    nome = quote(NOME_CANDIDATO, safe="")
    return f"{URL_BASE_DIARIO_OFICIAL}1/0/0/{nome}/0/"


def extrair_resultados(conteudo_html):
    soup = BeautifulSoup(conteudo_html, "html.parser")
    total_elemento = soup.select_one("span.sw_qtde_resultados")
    if total_elemento is None:
        raise ValueError(
            "A página não contém o total de resultados esperado "
            "(span.sw_qtde_resultados)."
        )

    total_texto = total_elemento.get_text(strip=True)
    if not total_texto.isdecimal():
        raise ValueError(f"Total de resultados inválido: {total_texto!r}.")
    total = int(total_texto)

    publicacoes = []
    for item in soup.select(".dof_publicacao_diario"):
        link = item.find("a", href=True)
        if link is None:
            continue

        imagem = item.find("img", alt=True)
        descricao = imagem["alt"].strip() if imagem else ""
        edicao = None
        correspondencia = re.search(
            r"edi[cç][aã]o\s*n[ºo°.]?\s*([\d.]+)",
            descricao,
            flags=re.IGNORECASE,
        )
        if correspondencia:
            edicao = correspondencia.group(1).replace(".", "")

        publicacoes.append(
            {
                "edicao": edicao,
                "descricao": descricao,
                "url": urljoin(URL_BASE_DIARIO_OFICIAL, link["href"]),
            }
        )

    return total, publicacoes


def enviar_email(assunto, corpo_html):
    if not EMAIL_REMETENTE or not EMAIL_SENHA_APP or not EMAIL_DESTINO:
        raise RuntimeError(
            "Configure EMAIL_REMETENTE, EMAIL_SENHA_APP e EMAIL_DESTINO."
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = assunto
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = EMAIL_DESTINO
    msg.attach(MIMEText(corpo_html, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(EMAIL_REMETENTE, EMAIL_SENHA_APP)
        server.sendmail(EMAIL_REMETENTE, EMAIL_DESTINO, msg.as_string())


def notificar_falha(erro, url_busca):
    mensagem = html.escape(str(erro))
    enviar_email(
        "⚠️ [Concurso Valinhos] Falha ao consultar o Diário Oficial",
        (
            f"<p>Não foi possível consultar a busca de "
            f"<strong>{html.escape(NOME_CANDIDATO)}</strong>.</p>"
            f"<p>Erro: {mensagem}</p>"
            f"<p><a href='{html.escape(url_busca, quote=True)}'>"
            "Abrir a busca oficial</a>.</p>"
        ),
    )


def notificar_possivel_convocacao(total, publicacoes, url_busca):
    itens = []
    for publicacao in publicacoes:
        edicao = publicacao["edicao"] or "Edição não identificada"
        descricao = publicacao["descricao"] or edicao
        itens.append(
            "<li>"
            f"<strong>{html.escape(descricao)}</strong> — "
            f"<a href='{html.escape(publicacao['url'], quote=True)}'>"
            "Abrir publicação</a>"
            "</li>"
        )

    if not itens:
        itens.append(
            "<li>Os detalhes não foram extraídos; consulte a busca oficial.</li>"
        )

    enviar_email(
        "🚨 [Concurso Valinhos] Possível convocação no Diário Oficial",
        (
            f"<p>A busca pelo nome <strong>{html.escape(NOME_CANDIDATO)}</strong> "
            f"retornou <strong>{total}</strong> publicações.</p>"
            f"<p>Como o total ultrapassou {LIMIAR_RESULTADOS}, isso pode indicar "
            "uma convocação, mas não confirma por si só que você foi convocado. "
            "Confira o conteúdo das publicações oficiais.</p>"
            f"<ul>{''.join(itens)}</ul>"
            f"<p><a href='{html.escape(url_busca, quote=True)}'>"
            "Ver todos os resultados da busca oficial</a>.</p>"
        ),
    )


def main():
    url_busca = construir_url_busca()
    try:
        resposta = requests.get(url_busca, headers=HEADERS, timeout=30)
        resposta.raise_for_status()
        total, publicacoes = extrair_resultados(resposta.text)
    except (requests.RequestException, ValueError) as erro:
        print(f"Falha ao consultar o Diário Oficial: {erro}")
        notificar_falha(erro, url_busca)
        raise

    print(
        f"Busca do Diário Oficial para {NOME_CANDIDATO!r}: "
        f"{total} publicação(ões) encontrada(s)."
    )
    if total > LIMIAR_RESULTADOS:
        notificar_possivel_convocacao(total, publicacoes, url_busca)
        print("Alerta de possível convocação enviado.")
    else:
        print(
            f"Sem alerta: o total não ultrapassou {LIMIAR_RESULTADOS}."
        )


if __name__ == "__main__":
    main()
