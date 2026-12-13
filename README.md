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

### Kérdések az erőforrás-kezeléshez
A CPU `request` azt adja meg, hogy minimum mennyi CPU-t kell biztosítania a Kubernetesnek ahhoz, hogy egyáltalán el tudja indítani a podot egy node-on, míg a `limit` a maximum, aminél többet akkor sem tud használni a konténer, ha amúgy lenne szabad erőforrás.

Ha egy konténer több CPU-t akarna használni a limitjénél, akkor a Kubernetes nem lövi ki a podot, csak lekorlátozza a CPU-idejét, ezt hívják CPU throttlingnak. Ilyenkor az app megy tovább, csak lassabb lesz. Memóriánál viszont ez máshogy működik, ott ha túllépi a limitet, akkor lelövi a folyamatot `OOMKilled` hibával, és újraindul a konténer.

A CPU `request` a HPA miatt is nagyon fontos, mert a HPA a százalékos célértéket, ami nálam 50%, mindig ehhez a `request` értékhez képest számolja ki, nem a limithez. Ha nincs beállítva CPU `request`, akkor a HPA nem is tudja megmondani hány százalékon megy a pod, szóval nem is fog tudni skálázni.

A high-load tesztnél egyértelműen a `python-backend` fogyasztja a legtöbb CPU-t, mert itt fut a prímszám-számítás a `/api/compute` hívásokra. Ez a `kubectl top pods` méréseimen is jól látszott, mert amíg a backend podok 200m fölé is mentek, az nginx 0m-en, a load generator pedig csak pár millicore-on volt, mivel az csak a kéréseket küldözgeti.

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

### Hogyan függ össze a CPU request, a kihasználtság és a HPA?
A HPA a `metrics-server` adataiból nézi, hogy mennyit használ a `python-backend`, és ezt elosztja a beállított 100m-es CPU requesttel, ebből jön ki a százalékos érték. Ha például a podok átlagban 50m CPU-t használnak, az pont 50%. Ha ennél feljebb megy a terhelés, akkor a HPA elkezd új podokat indítani egészen a beállított 5-ös maximumig, hogy szétoszoljon köztük a terhelés. Amikor meg leesik a CPU 50% alá, akkor nagyjából 5 percet vár még, hogy ne ugráljon feleslegesen fel-le, és utána visszaveszi a replikák számát a minimum 2-re.

## 8. Hibatűrés

### Python backend pod törlése
Hibatűrésnél kipróbáltam, hogy törlök egy meglévő podot a következő paranccsal:
```bash
kubectl delete pod python-backend-5df4bd8cf5-pbhxn -n digz9p
```

Látható, hogy az új pod már azelőtt létrejött, hogy a másik pod megszűnt volna:
```text
kube@jump:~$ kubectl get pods -n digz9p -w
NAME                                    READY   STATUS        RESTARTS        AGE
nginx-frontend-79d7c864fd-95s6w         1/1     Running       3 (3h21m ago)   3h21m
python-backend-5df4bd8cf5-5bkbs         1/1     Running       0               13s
python-backend-5df4bd8cf5-mxl72         1/1     Running       0               3h4m
python-backend-5df4bd8cf5-pbhxn         1/1     Terminating   0               3h20m
python-load-generator-c48d8c44d-hzt6t   1/1     Running       0               40m
```

És ebben az állapotban is válaszol a kérésekre, hiszen maradt még egy érintetlen pod:
```text
kube@jump:~$ curl -s http://10.254.0.88:31556/api/info
{"hostname":"python-backend-5df4bd8cf5-62xp7","version":"1.0.0"}
```

### Nginx frontend pod törlése
Ezután letöröltem az Nginx podot is, majd egyből lekérdeztem a frontendet:
```text
kube@jump:~$ kubectl delete pod -l app=frontend -n digz9p
pod "nginx-frontend-f5f9dbf-pxbzd" deleted
kube@jump:~$ curl -s http://10.254.0.88:31556 | head -n 5
kube@jump:~$ curl -s http://10.254.0.88:31556 | head -n 5
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Kubernetes Homework</title>
```

Mivel az `nginx-frontend` csak 1 replikával fut, az első `curl` még nem kapott választ, amíg a Kubernetes újraindította a podot, de a második kérésre már automatikusan elindult az új pod és újra kiszolgálta az oldalt.

### Hogyan működik a hibatűrés a Kubernetesben?
A `Deployment` írja le, hogy mi fusson a klaszteren, tehát milyen image-ből, milyen beállításokkal és hány pod legyen belőle, plusz ő kezeli a frissítéseket meg a rollbacket is. A `Deployment` alatt lévő `ReplicaSet` felel azért, hogy tényleg mindig meglegyen a kért darabszámú futó pod, szóval ha egyet törlök vagy leáll, rögtön indít helyette egy újat.

A `Service` azért kell, mert a podok IP-címe újraindításkor mindig változik, a service viszont ad egy fix nevet és címet, mint nálam a `python-backend:8080`, és szétosztja a kéréseket a működő podok között load balancinggal.

Pont emiatt nem töri el véglegesen az appot, ha törlök egy podot, mert a `ReplicaSet` azonnal pótolja, a `Service` meg csak az élő podokra küld forgalmat. A `python-backend`-nél a 2 replika miatt észre sem lehetett venni a törlést, az `nginx-frontend`-nél meg csak 1 replika volt, így ott az első kérés még nem ment át, de pár másodperc múlva már elindult az új pod és megint működött.

Ha egy Python podot törlök, attól még a HPA által beállított replikaszám nem csökken le, a `ReplicaSet` rögtön visszapótolja a hiányzó podot az aktuális darabszámra. A HPA csak akkor emelne ezen, ha a kieső pod miatt a többi podon tartósan 50% fölé menne a CPU terhelés.

## 9. Helm
Létrehoztam a `helm create webapp` paranccsal a helm mappában egy új helm projektet. A `Chart.yaml`-ben átírtam az alap adatokat illetve a `values.yaml`-ben elkészítettem a nekem szükséges definíciókat illetve létrehoztam a template-eket a templates mappában, a templates-ben megadtam az összes kötelezően paraméterezhető mezőt, amik ugyanazok a fájlok amik a `k8s` mappában is találhatók mint pl. a python deployment vagy service csak paraméterekkel adható meg például a port vagy, hogy mekkora erőforrást használhat. A legérdekesebb paraméter a configmap hiszen itt meg kellett oldani, hogy ha a configmapban (azaz pl. a loadgenerator config részében) valami változik akkor a deployment és a podok is változzanak amit úgy oldottam meg, hogy számol belőle egy sha256-os hash-t és így minden változtatáskor biztosan frissülni fognak a podok is.

Telepítés előtt leellenőriztem a chartot a `helm lint` és a `helm template webapp ./helm/webapp --namespace digz9p` parancsokkal, így biztos volt, hogy mind a 8 Kubernetes YAML hibátlanul legenerálódik:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ helm lint ./helm/webapp
==> Linting ./helm/webapp
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed
```

Helm futtatása a `deploy.sh` script segítségével történik ami ellenőrzi, hogy fel van-e telepítve a helm, majd feltölti a helmbe az én helm chart-omat és utána az én namespace-emben le is futtatja, végül pedig kiírja az állapotát.

Így futtatva a következőket:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ chmod +x deploy.sh
kube@jump:~/work/digz9p/kontener-k8s-homework$ ./deploy.sh
Release "webapp" does not exist. Installing it now.
NAME: webapp
LAST DEPLOYED: Sun Dec 13 10:39:50 2026
NAMESPACE: digz9p
STATUS: deployed
REVISION: 1
TEST SUITE: None
NAME: webapp
LAST DEPLOYED: Sun Dec 13 10:39:50 2026
NAMESPACE: digz9p
STATUS: deployed
REVISION: 1
TEST SUITE: None
```

Már éltek is a podok:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl get po -n digz9p
NAME                                     READY   STATUS    RESTARTS   AGE
nginx-frontend-59bb7f4d65-sjdgp          1/1     Running   0          23s
python-backend-5df4bd8cf5-5cqqw          1/1     Running   0          23s
python-backend-5df4bd8cf5-5fmv9          1/1     Running   0          23s
python-load-generator-758f645588-w8mhs   1/1     Running   0          23s
```

Ha most módosítom a `values.yaml`-ben a `requestInterval`-t 1-ről 2-re majd utána nyomok újra egy `./deploy.sh`-t akkor a parancsot követően:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ ./deploy.sh
Release "webapp" has been upgraded. Happy Helming!
NAME: webapp
LAST DEPLOYED: Sun Dec 13 10:43:26 2026
NAMESPACE: digz9p
STATUS: deployed
REVISION: 2
TEST SUITE: None
NAME: webapp
LAST DEPLOYED: Sun Dec 13 10:43:26 2026
NAMESPACE: digz9p
STATUS: deployed
REVISION: 2
TEST SUITE: None
```

Látszik, hogy a `REVISION` az 2, azaz frissült a helm. A `helm list -n digz9p` paranccsal is látszik az új verzió és az állapota:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ helm list -n digz9p
NAME    NAMESPACE       REVISION        UPDATED                                 STATUS          CHART                   APP VERSION
webapp  digz9p          2               2026-12-13 10:43:26.623064753 +0000 UTC deployed        home-work-digz9p-1.0.0  1.0
```

Ha most futtatok egy `helm get values webapp -n digz9p -a` parancsot akkor megkapom, hogy a helm mit lát, mi van a `values.yaml`-ben, ami nekem releváns rész a load generatornak a config része ahol:
```yaml
loadGenerator:
  config:
    backendUrl: http://python-backend:8080
    computeDuration: 5
    concurrentRequests: 3
    requestInterval: 2
```

Látható, hogy a `requestInterval` már 2, míg a korábbi configban 1 volt.

És ellenőrizve, hogy a podon belül is biztosan annyi-e:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl logs deployment/python-load-generator -n digz9p | head -n 3
2026-12-13 10:43:36,276 [INFO] Load generator started: url=http://python-backend:8080/api/compute interval=2.0s duration=5.0s concurrency=3
```

Itt is látható, hogy az interval 2.0s.

Ezt követően uninstalláltam a `helm uninstall` paranccsal:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ helm uninstall webapp -n digz9p
release "webapp" uninstalled
```

Így ezután a namespace-emben semmilyen resource nem maradt, mivel a helm mindent, amit a release részeként létrehozott — a 3 deploymentet, a 2 service-t, a 2 configmapet, a HPA-t és ezek podjait — törölt is maga után:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl get all -n digz9p
No resources found in digz9p namespace.
```

Viszont maga a namespace megmarad, mivel a helm nem töröl namespace-t:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl get ns digz9p
NAME     STATUS   AGE
digz9p   Active   12m
```

Ha pedig ismét futtatom a `./deploy.sh`-t, akkor ismételten települ az appom, és egyből elindulnak a podok is:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ ./deploy.sh
Release "webapp" does not exist. Installing it now.
NAME: webapp
LAST DEPLOYED: Sun Dec 13 10:59:34 2026
NAMESPACE: digz9p
STATUS: deployed
REVISION: 1
TEST SUITE: None
NAME: webapp
LAST DEPLOYED: Sun Dec 13 10:59:34 2026
NAMESPACE: digz9p
STATUS: deployed
REVISION: 1
TEST SUITE: None
```

```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl get po -n digz9p
NAME                                     READY   STATUS    RESTARTS   AGE
nginx-frontend-59bb7f4d65-2q526          1/1     Running   0          105s
python-backend-5df4bd8cf5-6xgsx          1/1     Running   0          60s
python-backend-5df4bd8cf5-bngrp          1/1     Running   0          60s
python-backend-5df4bd8cf5-g994g          1/1     Running   0          105s
python-backend-5df4bd8cf5-tlc56          1/1     Running   0          105s
python-backend-5df4bd8cf5-vj57g          1/1     Running   0          45s
python-load-generator-5d55b9cd86-mv5xd   1/1     Running   0          105s
```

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

### Konfiguráció- és alkalmazásfrissítések

#### Nginx ConfigMap (HTML) frissítés
Ezt követően módosítottam az `index.html`-ben a `H1` tagben lévő címet az Nginx ConfigMapjában, újraindítottam a deploymentet és kipróbáltam:
![Kép az update-elt nginxről a laptopomon](assets/kep2.png)

Az első kérésre még a régi jelent meg, mert a rolling update során az új pod mellett még rövid ideig élt a régi is és az szolgálta ki a kérésemet, de a második kérésre már a frissített oldal jött vissza.

#### Python alkalmazás frissítése
Ezt követően kicseréltem a Python deploymentjében az image-et az előre elkészített `2.0`-ás verzióra, majd figyeltem a rolloutot:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl apply -f k8s/python/deployment.yaml
kubectl rollout status deployment/python-backend -n digz9p
deployment.apps/python-backend configured
Waiting for deployment spec update to be observed...
Waiting for deployment spec update to be observed...
Waiting for deployment "python-backend" rollout to finish: 0 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "python-backend" rollout to finish: 1 old replicas are pending termination...
deployment "python-backend" successfully rolled out
```
Ezt követően már a `2.0`-ás verzióból kaptam a választ:
![Kép az update-elt pythonról a laptopomon](assets/kep3.png)

#### Load-generator ConfigMap frissítés
Végül átírtam az intervallumot a load-generator ConfigMapjában `15`-ről `10`-re, újraindítottam a deploymentet, ami a log alapján át is vette az új értéket:
```text
kube@jump:~/work/digz9p/kontener-k8s-homework$ kubectl logs deployment/python-load-generator -n digz9p | head -n 5
Found 3 pods, using pod/python-load-generator-6dc6df649c-w7k99
2026-12-12 20:13:26,183 [INFO] Load generator started: url=http://python-backend:8080/api/compute interval=10.0s duration=0.2s concurrency=1
2026-12-12 20:13:26,491 [INFO] HTTP 200 {"calculation":"prime numbers","execution_time":0.2,"hostname":"python-backend-5dbc679fb4-nvpkx","result":4109}
2026-12-12 20:13:36,703 [INFO] HTTP 200 {"calculation":"prime numbers","execution_time":0.2,"hostname":"python-backend-5dbc679fb4-nvpkx","result":3562}
2026-12-12 20:13:46,910 [INFO] HTTP 200 {"calculation":"prime numbers","execution_time":0.2,"hostname":"python-backend-5dbc679fb4-nvpkx","result":3100}
2026-12-12 20:13:57,144 [INFO] HTTP 200 {"calculation":"prime numbers","execution_time":0.23,"hostname":"python-backend-5dbc679fb4-4lczl","result":3286}
```
