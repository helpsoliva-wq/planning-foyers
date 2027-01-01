# BDM : l'appli et le moteur de calcul dans une seule boîte. Les écrans sont déjà fabriqués (web/dist).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 bdm
WORKDIR /bdm
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY planning_foyers planning_foyers
COPY appli appli
COPY web/dist web/dist
RUN mkdir -p /bdm/donnees && chown -R bdm:bdm /bdm/donnees
USER bdm
VOLUME /bdm/donnees
EXPOSE 8000
# Un seul processus : les calculs en cours sont gardés en mémoire.
CMD ["python", "-m", "uvicorn", "appli.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
