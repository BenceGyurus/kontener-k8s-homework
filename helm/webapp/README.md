# home-work-digz9p Helm chart

Ez a Helm chart telepíti a kétszintű Nginx és Python webes alkalmazást, a hozzá tartozó load generatort, valamint a HPA-t a python backend-hez.

## Telepített erőforrások
- `python-backend` Deployment, ClusterIP Service és `python-hpa` HPA
- `nginx-frontend` Deployment, NodePort Service és `nginx-config` ConfigMap
- `python-load-generator` Deployment és `load-generator-config` ConfigMap

## Használat

Telepítés vagy frissítés a gyökérkönyvtárból a `deploy.sh` szkripttel:
```bash
./deploy.sh
```

Vagy közvetlenül Helm paranccsal:
```bash
helm upgrade --install webapp ./helm/webapp --namespace digz9p --create-namespace
```

Eltávolítás:
```bash
helm uninstall webapp -n digz9p
```

## Főbb konfigurálható paraméterek (`values.yaml`)

| Kulcs | Alapérték | Leírás |
| --- | --- | --- |
| `python.image.repository` | `ghcr.io/bencegyurus/kontener-k8s-homework` | Python image neve |
| `python.image.tag` | `"1.0"` | Python image verziója |
| `python.replicas` | `2` | Backend kezdő replikaszáma |
| `python.service.port` | `8080` | Backend ClusterIP portja |
| `hpa.minReplicas` | `2` | Minimum backend replikaszám |
| `hpa.maxReplicas` | `5` | Maximum backend replikaszám |
| `hpa.targetCPUUtilizationPercentage` | `50` | Skálázási CPU küszöb |
| `nginx.replicas` | `1` | Frontend replikaszáma |
| `nginx.service.nodePort` | `31556` | Külső NodePort |
| `loadGenerator.replicas` | `1` | Load generator replikaszáma |
| `loadGenerator.config.backendUrl` | `http://python-backend:8080` | Backend Service URL |
| `loadGenerator.config.requestInterval` | `1` | Kérések közötti szünet másodpercben |
| `loadGenerator.config.computeDuration` | `5` | Számítás hossza másodpercben |
| `loadGenerator.config.concurrentRequests` | `3` | Párhuzamos kérések száma |
