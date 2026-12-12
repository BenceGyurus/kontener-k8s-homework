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

Miután lefuttattam az Nginx és a Python backend manifesteket, ellenőriztem, hogy elindultak a podok:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework/k8s/load-generator$ kubectl get po -n digz9p
NAME                              READY   STATUS    RESTARTS        AGE
nginx-frontend-79d7c864fd-95s6w   1/1     Running   3 (7m34s ago)   8m1s
python-backend-5df4bd8cf5-n8r9v   1/1     Running   0               7m54s
python-backend-5df4bd8cf5-pbhxn   1/1     Running   0               6m53s
```

## 5. Terhelésgenerálás
A load generator paramétereit a `load-generator-config` ConfigMap adja meg, így a Python kódot nem kell módosítani a terhelés állításához:
- `BACKEND_URL`: `http://python-backend:8080` (a backend Service DNS címe)
- `REQUEST_INTERVAL`: `1` (szünet a kéréssorozatok között másodpercben)
- `COMPUTE_DURATION`: `5` (egyes `/api/compute` számítások hossza másodpercben)
- `CONCURRENT_REQUESTS`: `3` (egyszerre indított párhuzamos kérések száma)

| Kísérlet | `REQUEST_INTERVAL` | `COMPUTE_DURATION` | `CONCURRENT_REQUESTS` | Várható hatás |
| --- | --- | --- | --- | --- |
| **Low load** | `"15"` | `"0.2"` | `"1"` | ~5–15% CPU, marad 2 replikán |
| **Medium load** | `"4"` | `"0.8"` | `"1"` | ~30–45% CPU, láthatóan nő a CPU (még nem maxol ki) |
| **High load** | `"1"` | `"2"` | `"5"` | Magas CPU → HPA felskáláz max 5 replikára |

Mivel ezek környezeti változóként kerülnek be a podba, a ConfigMap módosítása után újra kell indítani a deploymentet, hogy átvegye az új értékeket:
```bash
kubectl rollout restart deployment/python-load-generator -n digz9p
```

### Low load
A parancs kiadása után el is kezdődött a terhelés; ez még nagyon alacsony volt, így a replikák száma a minimumon maradt:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl top pods -n digz9p
NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-79d7c864fd-95s6w          0m           7Mi
python-backend-5df4bd8cf5-mxl72          1m           27Mi
python-backend-5df4bd8cf5-pbhxn          11m          27Mi
python-load-generator-74dfd5f988-fmff7   1m           28Mi
```

### Medium load
Ezt követően feljebb raktam a terhelést a táblázatban látható közepes értékekre, és figyeltem, hogy felskáláz-e:
```text
Every 2.0s: kubectl top po -n digz9p                                                                                                                  jump: Sat Dec 12 18:47:21 2026

NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-79d7c864fd-95s6w          0m           7Mi
python-backend-5df4bd8cf5-5m5kr          84m          27Mi
python-backend-5df4bd8cf5-mxl72          88m          27Mi
python-backend-5df4bd8cf5-pbhxn          38m          27Mi
python-load-generator-759754f54d-lqx5n   2m           28Mi
```

### High load
Felraktam végül a táblázatban látható magas terhelésre, és ismét figyeltem, hogyan alakul a terheltség:
```text
Every 2.0s: kubectl top po -n digz9p                                                                                                                  jump: Sat Dec 12 18:56:03 2026

NAME                                    CPU(cores)   MEMORY(bytes)
nginx-frontend-79d7c864fd-95s6w         0m           7Mi
python-backend-5df4bd8cf5-22j4l         208m         27Mi
python-backend-5df4bd8cf5-5m5kr         227m         27Mi
python-backend-5df4bd8cf5-mxl72         283m         28Mi
python-backend-5df4bd8cf5-pbhxn         294m         27Mi
python-backend-5df4bd8cf5-sfhng         69m          27Mi
python-load-generator-5b7b8fc7f-qsdjg   6m           28Mi
```

## 6. Erőforrás-kezelés
Mindhárom deploymenthez beállítottam a feladat által kért CPU és memória request/limit értékeket:

| Komponens | CPU request | CPU limit | Memória request | Memória limit |
| --- | --- | --- | --- | --- |
| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |
| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |
| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |

A `kubectl top pods -n digz9p` mérések az előző fejezetben láthatók a három terhelési szint mellett.

<!-- TODO: Az 5 elméleti kérdés megválaszolása (CPU request vs limit, CPU throttling, memory OOMKilled, HPA + CPU request kapcsolata, melyik komponens fogyasztja a legtöbb CPU-t) -->

## 7. HPA (Horizontal Pod Autoscaling)
A `k8s/python/hpa.yaml` fájlban létrehoztam a `python-hpa` nevű (`autoscaling/v2`) HPA-t a `python-backend` deploymenthez. Ebben definiálva lett, hogy minimum `2`, maximum `5` replika futhat belőle, és `50%`-os CPU terheltség felett kell új podokat létrehoznia.

### A – Alacsony terhelés (minimum 2 replika)
Alacsony terhelés mellett a CPU kihasználtság `6%` körül maradt, így a HPA megtartotta a minimum `2` replikát:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl get hpa -n digz9p
NAME         REFERENCE                   TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 6%/50%   2         5         2          135m
```

### B – Terhelés növelése (felskálázás 3, majd max 5 replikára)
A közepes terhelésnél a HPA `3` replikára emelte a podok számát; az összterhelés így alakult `3` replikával, látható, hogy ez a `3` replika már bőven elbírta az adott terhelést:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl get hpa -n digz9p
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 28%/50%   2         5         3          139m
```

A magas terhelés (`High load`) pedig megemelte a replikaszámot a maximum `5`-re (lásd az 5. fejezetben az 5 futó `python-backend` pod CPU mérését), és nem lépte túl a beállított limitet.

### C – Visszaskálázás (vissza 2 replikára)
Majd visszaállítottam az alacsony terhelésre, és így ~5 perc után magától visszaálltak a replikák `2`-re:
```text
Every 2.0s: kubectl top po -n digz9p                                                                                                                  jump: Sat Dec 12 19:14:20 2026

NAME                                    CPU(cores)   MEMORY(bytes)
nginx-frontend-79d7c864fd-95s6w         0m           7Mi
python-backend-5df4bd8cf5-mxl72         1m           27Mi
python-backend-5df4bd8cf5-pbhxn         11m          27Mi
python-load-generator-c48d8c44d-hzt6t   1m           28Mi
```

A `kubectl describe hpa python-hpa -n digz9p` kimenetében az `Events` résznél jól látszik a teljes skálázási történet (`3`, `4`, `5` replika fel, majd vissza `2`-re):
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl describe hpa python-hpa -n digz9p
Name:                                                  python-hpa
Namespace:                                             digz9p
Labels:                                                <none>
Annotations:                                           <none>
CreationTimestamp:                                     Sat, 12 Dec 2026 16:28:35 +0000
Reference:                                             Deployment/python-backend
Metrics:                                               ( current / target )
  resource cpu on pods  (as a percentage of request):  2% (2m) / 50%
Min replicas:                                          2
Max replicas:                                          5
Deployment pods:                                       2 current / 2 desired
Conditions:
  Type            Status  Reason            Message
  ----            ------  ------            -------
  AbleToScale     True    ReadyForNewScale  recommended size matches current size
  ScalingActive   True    ValidMetricFound  the HPA was able to successfully calculate a replica count from cpu resource utilization (percentage of request)
  ScalingLimited  True    TooFewReplicas    the desired replica count is less than the minimum replica count
Events:
  Type    Reason             Age                   From                       Message
  ----    ------             ----                  ----                       -------
  Normal  SuccessfulRescale  50m (x3 over 167m)    horizontal-pod-autoscaler  New size: 4; reason: cpu resource utilization (percentage of request) above target
  Normal  SuccessfulRescale  30m                   horizontal-pod-autoscaler  New size: 3; reason: cpu resource utilization (percentage of request) above target
  Normal  SuccessfulRescale  21m (x3 over 167m)    horizontal-pod-autoscaler  New size: 5; reason: cpu resource utilization (percentage of request) above target
  Normal  SuccessfulRescale  3m48s (x4 over 161m)  horizontal-pod-autoscaler  New size: 2; reason: All metrics below target
```

<!-- TODO: CPU request / CPU utilization / HPA skálázás összefüggésének magyarázata (6.2) -->

## 8. Hibatűrés
<!-- TODO: Python és Nginx pod törlés + a 7.3-as 5 elméleti kérdés megválaszolása -->

## 9. Helm
<!-- TODO: Helm chart leírása, deploy.sh használata, 9.5 A-F kísérletek és az uninstall kérdés megválaszolása -->

## 10. Teszteredmények

### Alap működés és frontend elérése
A következő paranccsal tudom az általam választott portot továbbítani a gépemre, hogy meg tudjam nyitni a böngészőmben:
```bash
ssh -i ~/.ssh/kulcs.pem -L 31556:10.254.0.88:31556 kube@130.127.132.222
```
Az IP-cím az 1-es node-nak az IP-címe, de írhattam volna a masternek vagy bármelyik másik node-nak az IP-címét is, mivel a service elvégzi a routingot is a load balancing mellett.

A parancs lefuttatása után a böngészőmben is meg tudom nyitni az Nginx-et:
![Kép az nginxről a laptopomon](assets/kep1.png)

Ha a message gombra kattintok, akkor a következő üzenetet kapom:
```json
{
  "application": "Kubernetes homework",
  "message": "Hello from Python!"
}
```

Ha pedig az info gombra, akkor a következőt:
```json
{
  "hostname": "python-backend-5df4bd8cf5-n8r9v",
  "version": "1.0.0"
}
```

A compute gombra kattintva pedig a következő választ kapom:
```json
{
  "calculation": "prime numbers",
  "execution_time": 5,
  "hostname": "python-backend-5df4bd8cf5-n8r9v",
  "result": 26999
}
```

### Load balancing tesztelése
A következő parancsot futtatva 6-szor lekérdezem az Nginx-en keresztül a Python backendet, amivel jól látható, hogy több különböző podtól kapok választ (a compute gomb megnyomása miatt felskálázódott a backend, így ekkor több mint a minimum 2 pod futott belőle):
```bash
for i in {1..6}; do curl -s http://10.254.3.176:31556/api/info; echo; done
```

A válasz a következő volt:
```text
{"hostname":"python-backend-5df4bd8cf5-mxl72","version":"1.0.0"}

{"hostname":"python-backend-5df4bd8cf5-mxl72","version":"1.0.0"}

{"hostname":"python-backend-5df4bd8cf5-h7nqb","version":"1.0.0"}

{"hostname":"python-backend-5df4bd8cf5-n8r9v","version":"1.0.0"}

{"hostname":"python-backend-5df4bd8cf5-pbhxn","version":"1.0.0"}

{"hostname":"python-backend-5df4bd8cf5-h7nqb","version":"1.0.0"}
```

<!-- TODO: A további tesztek (HPA, pod törlés, ConfigMap/image frissítés, Helm) eredményei -->
