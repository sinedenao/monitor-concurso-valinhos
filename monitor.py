import json
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
from bs4 import BeautifulSoup

URL_CONCURSO = "https://camaravalinhos.sp.gov.br"
ARQUIVO_HISTORICO = "historico.json"

EMAIL_REMETENTE = os.environ["EMAIL_REMETENTE"]
EMAIL_SENHA_APP = os.environ["EMAIL_SENHA_APP"]
EMAIL_DESTINO = os.environ["EMAIL_DESTINO"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def buscar_anexos_atuais():
    resposta = requests.get(URL_CONCURSO, headers=HEADERS, timeout=30)
    resposta.raise_for_status()
    soup = BeautifulSoup(resposta.text, "html.parser")

    itens = []
    for link in soup.find_all("a", href=True):
        texto = " ".join(link.get_text(strip=True).split())
        href = link["href"].strip()
        if not texto:
            continue
        palavras_chave = ("edital", "convocação", "convocacao", "portaria", "resultado", "prorrogação", "prorrogacao", ".pdf")
        if any(p in texto.lower() or p in href.lower() for p in palavras_chave):
            url_completa = href if href.startswith("http") else f"https://camaravalinhos.sp.gov.br{href}"
            itens.append({"titulo": texto, "url": url_completa})

    # Remove duplicados mantendo a ordem
    vistos = set()
    unicos = []
    for item in itens:
        chave = (item["titulo"], item["url"])
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(item)
    return unicos


def enviar_email(assunto, corpo_html):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = assunto
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = EMAIL_DESTINO
    msg.attach(MIMEText(corpo_html, "html", "utf-8"))

    with smtplib.SMTP_SSL("://gmail.com", 465) as server:
        server.login(EMAIL_REMETENTE, EMAIL_SENHA_APP)
        server.sendmail(EMAIL_REMETENTE, EMAIL_DESTINO, msg.as_string())


def main():
    if os.path.exists(ARQUIVO_HISTORICO):
        with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as f:
            historico = json.load(f)
    else:
        historico = []

    atuais = buscar_anexos_atuais()

    if not atuais:
        enviar_email(
            "⚠️ [Concurso Valinhos] Atenção: nenhum anexo encontrado na página",
            f"<p>O robô acessou a <a href='{URL_CONCURSO}'>página do concurso</a>, mas não encontrou links. Verifique se o layout do site mudou.</p>"
        )
        return

    chaves_antigas = {(item["titulo"], item["url"]) for item in historico}
    novidades = [item for item in atuais if (item["titulo"], item["url"]) not in chaves_antigas]

    if novidades:
        lista_html = "".join(
            f"<li><strong>{item['titulo']}</strong> — <a href='{item['url']}'>Abrir link</a></li>"
            for item in novidades
        )
        corpo = f"""
        <h3>Novas publicações detectadas no Concurso 01/2024 - Câmara de Valinhos</h3>
        <p>Olá, Denis! Foram encontrados os seguintes novos itens na página oficial:</p>
        <ul>{lista_html}</ul>
        <p><a href="{URL_CONCURSO}">Acessar página completa do concurso</a></p>
        """
        enviar_email("🚨 [Concurso Valinhos] Nova publicação / convocação detectada!", corpo)

        with open(ARQUIVO_HISTORICO, "w", encoding="utf-8") as f:
            json.dump(atuais, f, ensure_ascii=False, indent=2)
        print(f"{len(novidades)} novidade(s) encontrada(s) e e-mail enviado.")
    else:
        print("Nenhuma novidade encontrada.")


if __name__ == "__main__":
    main()
