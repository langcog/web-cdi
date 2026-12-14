# Testing the Turkish forms locally

How to run the `add-instrument/turkish` branch of Web-CDI on your own computer
and try the Turkish forms: TİGE-I (Words and Gestures, 8–16 months) and
TİGE-II (Turkish "Words and Grammar", the counterpart of Words and Sentences,
16–36 months). The branch isn't on the live site
or staging yet:

## Steps

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
running, and `git`.

**First time on this computer:**

```bash
git clone https://github.com/langcog/web-cdi.git
cd web-cdi
git switch add-instrument/turkish

cp .env.example .env          # then set RDS_PASSWORD in .env to any value
docker compose build web
docker compose up -d db web
docker compose exec web ./manage.py migrate
docker compose exec web ./manage.py collectstatic --noinput
docker compose exec web ./manage.py load_instruments     # a few minutes
docker compose exec web ./manage.py createsuperuser      # your local login
```

**If you already run Web-CDI locally:**

```bash
git switch add-instrument/turkish && git pull
docker compose up -d db web
docker compose exec web ./manage.py migrate
docker compose exec web ./manage.py load_instruments
docker compose restart web    # picks up the Turkish translation
```

Use the commands above rather than `make docker-db-populate`, which doesn't
work on this branch yet.

## Known gaps

- The researcher dashboard is in English.
- In the "other languages" list, the names in brackets are in English.
- The background questionnaire keeps the English content (US dollars,
  pounds/ounces, zip code, ethnicity) until the team decides on local versions.
- Each sentence-complexity question also shows its options once as raw text
  under the question. Dutch shows the same thing on the live site.
