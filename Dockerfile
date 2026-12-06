# The Streamlit app only (D90): it reads the aggregated Parquet files of the
# newest export Release on GitHub, like Streamlit Community Cloud does. The
# pipeline (make all) needs Java 21, ~12 GB of RAM and ~26 GB of disk and runs
# outside this image.
#
#   docker build -t vrai-cout-logement .
#   docker run --rm -p 8501:8501 vrai-cout-logement      # http://localhost:8501
#   docker run --rm vrai-cout-logement python -m app.smoke   # check the Release

# Same Python as uv.lock and Streamlit Community Cloud (3.12)
FROM python:3.12.16-slim-trixie

# LightGBM's wheel needs the OpenMP runtime, absent from the slim image.
# packages.txt installs it on Streamlit Community Cloud (names only: no comments).
RUN apt-get update \
    && apt-get install --no-install-recommends -y libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
# app/requirements.txt is exported from uv.lock (exact pins, tested in CI).
COPY app/requirements.txt app/requirements.txt
RUN pip install -r app/requirements.txt

# The app imports a few pipeline constants (ml/, study/, commute/, ingestion/)
# and reads the cost assumptions from transform/dbt_project.yml.
# .dockerignore keeps data, models and secrets out.
COPY . .

RUN useradd --create-home --uid 1000 streamlit
USER streamlit

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"

CMD ["streamlit", "run", "app/main.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
