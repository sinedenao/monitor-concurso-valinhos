import json
import os
import smtplib
import unicodedata
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from io import BytesIO
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PdfReadError

URL_CONCURSO = (
    "https://www.camaravalinhos.sp.gov.br/"
    "imprensa/transparencia/Concursos-Publicos/1/2025/7784"
)
ARQUIVO_HISTORICO = "historico.json"
INSCRICAO_CANDIDATO = os.environ.get("INSCRICAO_CANDIDATO") or "1817335"
NOME_CANDIDATO = os.environ.get("NOME_CANDIDATO") or "DENIS DE PAULA"
CARGO_CANDIDATO = (
    os.environ.get("CARGO_CANDIDATO")
    or "ANALISTA TÉCNICO DE INFORMÁTICA"
)

EMAIL_REMETENTE = os.environ["EMAIL_REMETENTE"]
EMAIL_SENHA_APP = os.environ["EMAIL_SENHA_APP"]
EMAIL_DESTINO = os.environ["EMAIL_DESTINO"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def normalizar_texto(texto):
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(
        caractere for caractere in texto
        if not unicodedata.combining(caractere)
    )
    return " ".join(texto.upper().split())


def buscar_anexos_atuais():
    resposta = requests.get(URL_CONCURSO, headers=HEADERS, timeout=30)
    resposta.raise_for_status()
    soup = BeautifulSoup(resposta.text, "html.parser")

    itens = []
    vistos = set()
    for link in soup.find_all("a", href=True):
        titulo = " ".join(link.get_text(strip=True).split())
        href = link["href"].strip()
        url_completa = urljoin(URL_CONCURSO, href)
        url_sem_fragmento = url_completa.split("#", 1)[0]
        if (
            not titulo
            or ".pdf" not in url_sem_fragmento.lower()
            or "javascript:" in url_sem_fragmento.lower()
        ):
            continue

        chave = (titulo, url_completa)
        if chave not in vistos:
            vistos.add(chave)
            itens.append({"titulo": titulo, "url": url_completa})
    return itens


def verificar_candidato_no_pdf(item):
    resposta = requests.get(item["url"], headers=HEADERS, timeout=60)
    resposta.raise_for_status()

    leitor = PdfReader(BytesIO(resposta.content))
    texto_pdf = "\n".join(
        pagina.extract_text() or ""
        for pagina in leitor.pages
    )
    texto_normalizado = normalizar_texto(texto_pdf)

    encontrou_inscricao = INSCRICAO_CANDIDATO in texto_normalizado
    encontrou_nome = normalizar_texto(NOME_CANDIDATO) in texto_normalizado
    if encontrou_inscricao or encontrou_nome:
        return {
            "inscricao": encontrou_inscricao,
            "nome": encontrou_nome,
        }
    return None


def enviar_email(assunto, corpo_html):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = assunto
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = EMAIL_DESTINO
    msg.attach(MIMEText(corpo_html, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(EMAIL_REMETENTE, EMAIL_SENHA_APP)
        server.sendmail(EMAIL_REMETENTE, EMAIL_DESTINO, msg.as_string())


def main():
    if os.path.exists(ARQUIVO_HISTORICO):
        with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as arquivo:
            historico = json.load(arquivo)
    else:
        historico = []

    atuais = buscar_anexos_atuais()
    if not atuais:
        enviar_email(
            "⚠️ [Concurso Valinhos] Nenhum documento PDF encontrado",
            (
                f"<p>O robô acessou a <a href='{URL_CONCURSO}'>página "
                "do Concurso 01/2024</a>, mas não encontrou anexos PDF. "
                "Pode ser necessário verificar se o layout mudou.</p>"
            ),
        )
        return

    chaves_antigas = {
        (item["titulo"], item["url"])
        for item in historico
        if isinstance(item, dict)
        and "titulo" in item
        and "url" in item
    } if isinstance(historico, list) else set()

    novidades = [
        item for item in atuais
        if (item["titulo"], item["url"]) not in chaves_antigas
    ]

    if novidades:
        lista_html = "".join(
            f"<li><strong>{item['titulo']}</strong> — "
            f"<a href='{item['url']}'>Abrir link</a></li>"
            for item in novidades
        )
        corpo = f"""
        <h3>Novas publicações detectadas no Concurso 01/2024 - Câmara de Valinhos</h3>
        <p>Foram encontrados os seguintes novos documentos na página oficial:</p>
        <ul>{lista_html}</ul>
        <p><strong>Candidato:</strong> {NOME_CANDIDATO} ({INSCRICAO_CANDIDATO})</p>
        <p><strong>Cargo:</strong> {CARGO_CANDIDATO}</p>
        <p><a href="{URL_CONCURSO}">Acessar página do Concurso 01/2024</a></p>
        """
        enviar_email(
            "🚨 [Concurso Valinhos] Nova publicação detectada!",
            corpo,
        )

        mencoes = []
        for item in novidades:
            try:
                resultado = verificar_candidato_no_pdf(item)
            except (requests.RequestException, PdfReadError, ValueError):
                continue
            if resultado:
                mencoes.append((item, resultado))

        if mencoes:
            lista_mencoes = ""
            for item, resultado in mencoes:
                formas = []
                if resultado["inscricao"]:
                    formas.append("número de inscrição")
                if resultado["nome"]:
                    formas.append("nome")

                lista_mencoes += (
                    f"<li><strong>{item['titulo']}</strong> — "
                    f"<a href='{item['url']}'>Abrir documento</a>"
                    f"<br>Encontrado por: {' e '.join(formas)}</li>"
                )

            corpo_mencao = f"""
            <h3>Possível menção ao candidato em novo documento</h3>
            <p><strong>Candidato:</strong> {NOME_CANDIDATO}</p>
            <p><strong>Inscrição:</strong> {INSCRICAO_CANDIDATO}</p>
            <p><strong>Cargo:</strong> {CARGO_CANDIDATO}</p>
            <ul>{lista_mencoes}</ul>
            <p>Confirme o resultado abrindo o documento oficial.</p>
            """
            enviar_email(
                "🚨 [Concurso Valinhos] Seu nome ou inscrição apareceu em novo PDF!",
                corpo_mencao,
            )

        with open(ARQUIVO_HISTORICO, "w", encoding="utf-8") as arquivo:
            json.dump(atuais, arquivo, ensure_ascii=False, indent=2)
        print(f"{len(novidades)} novo(s) documento(s) encontrado(s).")
    else:
        print("Nenhuma novidade encontrada.")


if __name__ == "__main__":
    main()
