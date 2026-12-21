"""Une seule reprise pour les lectures HTTP sans risque de double facturation."""
import time

import requests


def get(url, *, metered=False, **kwargs):
    try:
        response = requests.get(url, **kwargs)
    except requests.ConnectTimeout:
        pass  # Connexion non établie, requête non transmise.
    except requests.ReadTimeout:
        if metered:
            raise
    else:
        if metered or response.status_code not in (500, 502, 503, 504):
            return response
    time.sleep(0.5)
    return requests.get(url, **kwargs)
