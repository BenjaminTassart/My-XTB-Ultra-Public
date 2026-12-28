"""Collecte périodique hors de Render, sans portefeuille ni clé de marché."""
from collections import defaultdict
from datetime import date
from http.client import IncompleteRead
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'scripts'))
from app import annual_reports as reports, annual_updates as updates
import build_amf_archive as amf
import build_sec_archive as sec

DILA = 'https://www.info-financiere.gouv.fr/api/explore/v2.1/catalog/datasets/flux-amf-new-prod/exports/json'
SEC = 'https://www.sec.gov/files/dera/data/financial-statement-data-sets/'
AGENT = 'My-XTB-Ultra-Public/1.0 (+https://github.com/BenjaminTassart/My-XTB-Ultra-Public/issues)'


def download(url, target, limit):
    agent = (os.getenv('SEC_USER_AGENT') or AGENT) if url.startswith(SEC) else AGENT
    request = Request(url, headers={'User-Agent': agent})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=90) as response, target.open('wb') as out:
                size = response.headers.get('Content-Length')
                while chunk := response.read(256 * 1024):
                    if out.tell() + len(chunk) > limit:
                        raise ValueError('Fichier trop volumineux')
                    out.write(chunk)
                if size is not None and int(size) != out.tell():
                    raise ConnectionError('Fichier incomplet')
                return
        except HTTPError as exc:
            exc.close()
            if exc.code not in (500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, ConnectionError, TimeoutError, IncompleteRead) as exc:
            if attempt == 2:
                raise OSError('Téléchargement interrompu') from exc
        time.sleep(2 ** (attempt + 1))


def index(folder, day):
    fields = ['uin_dat_amf', 'identificationsociete_iso_cd_lei', 'identificationsociete_iso_cd_isi',
              'url_de_recuperation', 'informationdeposee_inf_lng_inf']
    for code in ('003000', '300005'):
        params = dict(where=f"informationdeposee_inf_stp_pri='{code}' and uin_dat_amf >= date'{day.year-1}-01-01'",
                      order_by='uin_dat_amf desc', select=','.join(fields))
        target = folder / (code + '.json')
        download(DILA + '?' + urlencode(params), target, 8_000_000)
        data = json.loads(target.read_bytes())
        if not isinstance(data, list) or not data:
            raise ValueError('Index AMF indisponible')
        yield from data


def candidates(entries, sources, filed, day):
    """Sélection française par ISIN et LEI. Le document doit aussi confirmer le LEI."""
    by_isin = {f.isin: (s, f) for s, f in sources.items() if f.provider == 'amf'}
    latest = {}
    for r in entries:
        match = by_isin.get(r['identificationsociete_iso_cd_isi'])
        if not match:
            continue
        symbol, base = match
        lei = r['identificationsociete_iso_cd_lei']
        if lei and lei != base.entity:
            continue
        url = r['url_de_recuperation'] or ''
        path = url.removeprefix(reports.AMF_ROOT)
        if not url.startswith(reports.AMF_ROOT) or not reports.AMF_PATH.fullmatch(path):
            continue
        published = r['uin_dat_amf'][:10]
        if not filed.get(symbol, base.filed) < published <= day.isoformat():
            continue
        rank = (published, r['informationdeposee_inf_lng_inf'] == 'Français', path)
        if symbol not in latest or rank > latest[symbol][0]:
            latest[symbol] = rank, dict(symbol=symbol, isin=base.isin, lei=base.entity, filed=published, path=path)
    return {s: pair[1] for s, pair in latest.items()}


def sec_updates(path, sources, filed):
    ids = defaultdict(list)
    for symbol, source in sources.items():
        if source.provider == 'sec':
            ids[source.entity].append(symbol)
    latest = {}
    for sub in sec.submissions(path, ids):
        for symbol in ids[sub['cik']]:
            if date.fromisoformat(sub['filed']).isoformat() <= filed.get(symbol, sources[symbol].filed):
                continue
            rank = (sub['period'], sub['filed'], sub['adsh'])
            if symbol not in latest or rank > latest[symbol][0]:
                stock = dict(symbol=symbol, isin=sources[symbol].isin)
                latest[symbol] = rank, sec.statements(sub, stock)
    return {s: pair[1] for s, pair in latest.items()}


def collect(cursor, folder, day):
    sources = reports.SOURCES
    filed = cursor['filed']
    result = dict(through=cursor['through'], reports={}, checked=[])
    failed, skipped = [], []

    def accept(symbol, rows):
        try:
            if not rows:
                raise ValueError
            new = updates.checked(symbol, rows, day)
            previous = cursor['ends'].get(symbol, sources[symbol].years[0][0])
            if new.years[1][0] != previous:
                raise ValueError
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(symbol)
        else:
            result['reports'][symbol] = rows

    quarter = updates.next_quarter(cursor['through'])
    if quarter <= updates.last_closed_quarter(day):
        path = folder / 'sec.zip'
        try:
            download(SEC + quarter + '.zip', path, 180_000_000)
            fresh = sec_updates(path, sources, filed)
            for symbol, rows in fresh.items():
                accept(symbol, rows)
            result['through'] = quarter
            result['checked'].append('sec')
            print(f'SEC {quarter} · {len(fresh)} dossiers à vérifier')
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            failed.append('SEC')
    else:
        result['checked'].append('sec')
        print(f"SEC · dernier trimestre clos déjà intégré ({cursor['through']})")

    before = len(failed)
    try:
        pending = candidates(index(folder, day), sources, filed, day)
    except (OSError, ValueError, KeyError, TypeError):
        pending = {}
        failed.append('Index AMF')
    print(f'AMF · {len(pending)} dépôts à vérifier')
    for symbol, meta in pending.items():
        path = folder / 'report.zip'
        try:
            download(reports.AMF_ROOT + meta['path'], path, 130_000_000)
            accept(symbol, amf.statements(amf.extract(path, meta['lei']), meta))
        except OSError:
            failed.append(symbol)
        except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile):
            skipped.append(symbol)
        time.sleep(0.6)
    if len(failed) == before:
        result['checked'].append('amf')
    if skipped:
        print('Dossiers laissés en attente de vérification', ', '.join(sorted(skipped)))
    if failed:
        print('Sources à réessayer', ', '.join(sorted(failed)))
    print('Publications validées', len(result['reports']))
    return result, failed


if __name__ == '__main__':
    state = json.loads(Path(sys.argv[1]).read_text())
    with tempfile.TemporaryDirectory() as folder:
        batch, errors = collect(state, Path(folder), updates.today())
    Path(sys.argv[2]).write_text(json.dumps(batch, separators=(',', ':'), allow_nan=False))
    if errors:
        # Publier les dossiers valides, puis signaler les erreurs au planificateur.
        Path(sys.argv[2] + '.retry').touch()
