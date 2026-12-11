# kontener-k8s-homework

## 1. Alkalmazás áttekintése
Az elkészített programok az `apps` mappában találhatók.

### Python program
Megírtam Pythonban `flask` könyvtár használatával a kért programot:
- `/api/message`
- `/api/info`
- `/api/compute`
- `/health`

endpointokkal. A Python az `5000`-es porton fut. Ugyanez az alkalmazás az `APP_MODE` környezeti változótól függően két módban tud futni: `APP_MODE=server` esetén elindítja a Flask backendet, `APP_MODE=load-generator` esetén pedig a `requests` és `ThreadPoolExecutor` segítségével folyamatosan hívogatja a backend `/api/compute` endpointját. Így a backend és a load generator is ugyanazt a Docker image-et használja.

### Nginx konfig
Elkészítettem az `nginx.conf` fájlt, ami az `/api/` valamint a `/health` endpointra érkező kéréseket továbbküldi a `python-backend` service-hez (`http://python-backend:8080`), a `/` endpointra pedig az `index.html`-t szolgálja ki, ami egy egyszerű HTML fájl a backend endpointjaihoz.

## 2. Architektúra
```mermaid
flowchart TD
    Browser["Böngésző / HTTP kliens"] --> FrontendSvc["nginx-frontend Service (NodePort: 31556 -> 80)"]

    subgraph digz9p["Namespace: digz9p"]
        FrontendSvc --> FrontendDep["nginx-frontend Deployment (1 replika)"]
        NginxCM["nginx-config ConfigMap (nginx.conf, index.html)"] -.-> FrontendDep
        FrontendDep --> BackendSvc["python-backend Service (ClusterIP: 8080 -> 5000)"]
        BackendSvc --> BackendDep["python-backend Deployment (2-5 replika, APP_MODE=server)"]
        HPA["python-hpa (2-5 replika, CPU: 50%)"] -.-> BackendDep
        LoadGenCM["load-generator-config ConfigMap"] -.-> LoadGenDep["python-load-generator Deployment (1 replika, APP_MODE=load-generator)"]
        LoadGenDep --> BackendSvc
    end
```

## 3. Docker image készítése
A Python image-et GitHub Actions segítségével automatikusan készítem el (`v*.*.*` git tagekre) és `ghcr.io`-ról húzom le a feladat során. Ehhez elkészítettem a `v1.0.0` (`1.0`) és a `v2.0.0` (`2.0`) verziót is. Mivel a backend és a load generator is ugyanezt az image-et használja (`ghcr.io/bencegyurus/kontener-k8s-homework:1.0`), csak az `APP_MODE` környezeti változó különbözik közöttük.

Ha lokálisan szeretném lebuildelni az image-et:
```bash
cd apps/python-app
docker build -t ghcr.io/bencegyurus/kontener-k8s-homework:1.0 .
```

## 4. Kubernetes telepítés
Kuberneteshez a manifestek a `k8s` mappában találhatók. Létrehoztam a namespace-emet (`digz9p`) a `k8s/namespace.yml` segítségével, a feladat során végig ebben dolgozom.

### Nginx konfiguráció (`nginx-frontend`)
Elkészítettem az Nginx deploymentjét (`nginx-frontend`, 1 replika), ami a sima `nginx` image-et használja, a konténer portja `80`, és a `resources`-nál megadtam az előírt CPU (`50m` request / `250m` limit) és memória (`64Mi` request / `128Mi` limit) kereteket. Létrehoztam a `nginx-config` ConfigMapet (`configmap.yaml`), amibe beraktam az `index.html` és az `nginx.conf` tartalmát, majd a deploymentben felcsatoltam ezt volume-ként a `/usr/share/nginx/html/index.html` és a `/etc/nginx/conf.d/default.conf` útvonalakra. Végül megcsináltam a `nginx-frontend` `NodePort` service-t, ami a `31556`-os porton teszi elérhetővé a frontendet kívülről.

### Python backend konfiguráció (`python-backend`)
Az Nginxhez képest itt saját image-et használok a GHCR-ből (`ghcr.io/bencegyurus/kontener-k8s-homework:1.0`), `2` kezdő replikával és `APP_MODE="server"` változóval. A konténer belső portja `5000`, beállítottam rá a `/health` readiness és liveness probe-ot, valamint a `100m`/`500m` CPU és `128Mi`/`256Mi` memória limiteket. A hozzá tartozó `python-backend` `ClusterIP` service a `8080`-as portot továbbítja a podok `5000`-es portjára.

### Load generator konfiguráció (`python-load-generator`)
A `k8s/load-generator` mappában csináltam meg a `python-load-generator` deploymentet (`1` replika), ami ugyanazt a GHCR-es Python image-et használja `APP_MODE="load-generator"` módban, `50m`/`200m` CPU és `64Mi`/`128Mi` memória limitekkel. A terhelési paramétereket a `load-generator-config` ConfigMapből kapja meg környezeti változóként (`envFrom` segítségével).

### Parancsok futtatása
#### Namespace létrehozása:
```bash
cd k8s
kubectl apply -f namespace.yml
```
#### Nginx:
```bash
cd nginx
kubectl apply -f configmap.yaml -f deployment.yaml -f service.yaml
```
#### Python backend:
```bash
cd .. && cd python
kubectl apply -f deployment.yaml -f service.yaml -f hpa.yaml
```
#### Load generator:
```bash
cd .. && cd load-generator
kubectl apply -f configmap.yaml -f deployment.yaml
```

## 5. Terhelésgenerálás
A load generator paramétereit a `load-generator-config` ConfigMap adja meg, így a Python kódot nem kell módosítani a terhelés állításához:
- `BACKEND_URL`: `http://python-backend:8080` (a backend Service DNS címe)
- `REQUEST_INTERVAL`: `1` (szünet a kéréssorozatok között másodpercben)
- `COMPUTE_DURATION`: `5` (egyes `/api/compute` számítások hossza másodpercben)
- `CONCURRENT_REQUESTS`: `3` (egyszerre indított párhuzamos kérések száma)

Mivel ezek környezeti változóként kerülnek be a podba, a ConfigMap módosítása után újra kell indítani a deploymentet, hogy átvegye az új értékeket:
```bash
kubectl rollout restart deployment/python-load-generator -n digz9p
```
<!-- TODO: Low / Medium / High terhelési kísérletek eredményei -->

## 6. Erőforrás-kezelés
Mindhárom deploymenthez beállítottam a feladat által kért CPU és memória request/limit értékeket:

| Komponens | CPU request | CPU limit | Memória request | Memória limit |
| --- | --- | --- | --- | --- |
| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |
| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |
| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |

<!-- TODO: kubectl top pods -n digz9p kimenet + az 5 elméleti kérdés megválaszolása -->

## 7. HPA (Horizontal Pod Autoscaling)
A `k8s/python/hpa.yaml` fájlban létrehoztam a `python-hpa` nevű (`autoscaling/v2`) HPA-t a `python-backend` deploymenthez. Ebben definiálva lett, hogy minimum `2`, maximum `5` replika futhat belőle, és `50%`-os CPU terheltség felett kell új podokat létrehoznia.

<!-- TODO: A/B/C kísérletek + CPU request / utilization / HPA összefüggés -->

## 8. Hibatűrés
<!-- TODO: Python és Nginx pod törlés + a 7.3-as 5 elméleti kérdés megválaszolása -->

## 9. Helm
<!-- TODO: Helm chart leírása, deploy.sh használata, 9.5 A-F kísérletek és az uninstall kérdés megválaszolása -->

## 10. Teszteredmények
<!-- TODO: A 10.1 tesztek és a kötelező screenshotok / terminálkimenetek -->
