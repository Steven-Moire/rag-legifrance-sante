# monitoring/

Stack Prometheus + Grafana **locale**, pour valider que l'instrumentation
applicative des templates (GET `/v1/metrics`) fonctionne réellement — pas un
monitoring de prod.

## Ce que ça prouve

- Chaque template FastAPI expose `GET /v1/metrics` (format Prometheus) via
  `prometheus-fastapi-instrumentator` (`app_setup.register_metrics`) ;
  `templates/dashboard` l'expose via `prometheus-flask-exporter`.
- Prometheus scrape réellement ces endpoints et les données atterrissent dans
  Grafana (dashboard `service-overview.json` : request rate, p95 latency,
  taux d'erreur 5xx, total requêtes).

## Ce que ça NE prouve PAS

**Ce n'est pas un monitoring de production.** Comme pour `integration-tests/`
(voir son README, même principe), cette stack tourne en local via
`docker-compose.monitoring.yml`, scrape un service lancé à la main sur
l'hôte (`host.docker.internal`) — aucune hypothèse sur un Prometheus Operator,
un `ServiceMonitor` k8s, ou un backend d'alerting réellement installé sur un
cluster cible. Ces pièces-là restent spécifiques à l'infra de chaque projet,
volontairement non devinées ici (même raison que la `NetworkPolicy` absente
des manifests k8s — voir `CLAUDE.md` racine § Kubernetes/Helm).

**Pas d'alerting.** Aucune `PrometheusRule`/règle d'alerte n'est fournie —
ajouter ça supposerait un Alertmanager déployé quelque part, hors périmètre
d'un template générique.

## Usage

```bash
# 1. Lancer le service à observer (un seul à la fois, port 8000 par défaut)
cd templates/<service> && uvicorn src.main:app --port 8000
# ou, pour dashboard : python templates/dashboard/app.py --port 6000

# 2. Lancer la stack monitoring
make monitoring-up

# 3. Ouvrir
#    Prometheus → http://localhost:9090  (Status > Targets pour vérifier le scrape)
#    Grafana    → http://localhost:3000  (admin / admin par défaut, dashboard "atlas — Service overview")

make monitoring-down   # arrêt
```

Si le service tourne sur un port différent de 8000 (ou 6000 pour dashboard),
éditer `monitoring/prometheus.yml` — `targets: ["host.docker.internal:<port>"]`.

## Fichiers

```
monitoring/
├── prometheus.yml                              # scrape config
└── grafana/
    ├── provisioning/
    │   ├── datasources/datasource.yml           # Prometheus auto-déclaré
    │   └── dashboards/dashboards.yml             # pointe vers dashboards/
    └── dashboards/service-overview.json          # dashboard pré-construit
```
