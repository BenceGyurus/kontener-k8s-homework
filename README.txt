Hogyan működik a hibatűrés a Kubernetesben? (7.3)

1. Mi a Deployment szerepe?
A Deployment írja le, hogy mi fusson a klaszteren, tehát milyen image-ből, milyen beállításokkal és hány pod legyen belőle, plusz ő kezeli a frissítéseket meg a rollbacket is.

2. Mi a ReplicaSet szerepe?
A Deployment alatt lévő ReplicaSet felel azért, hogy tényleg mindig meglegyen a kért darabszámú futó pod, szóval ha egyet törlök vagy leáll, rögtön indít helyette egy újat.

3. Mi a Service szerepe?
A Service azért kell, mert a podok IP-címe újraindításkor mindig változik, a service viszont ad egy fix nevet és címet, mint nálam a python-backend:8080, és szétosztja a kéréseket a működő podok között load balancinggal.

4. Miért nem töri el véglegesen az alkalmazást egy pod törlése?
Pont emiatt nem töri el véglegesen az appot, ha törlök egy podot, mert a ReplicaSet azonnal pótolja, a Service meg csak az élő podokra küld forgalmat. A python-backendnél a 2 replika miatt észre sem lehetett venni a törlést, az nginx-frontendnél meg csak 1 replika volt, így ott az első kérés még nem ment át, de pár másodperc múlva már elindult az új pod és megint működött.

5. Mi történik a HPA replikaszámmal, amikor egy Python podot törlünk?
Ha egy Python podot törlök, attól még a HPA által beállított replikaszám nem csökken le, a ReplicaSet rögtön visszapótolja a hiányzó podot az aktuális darabszámra. A HPA csak akkor emelne ezen, ha a kieső pod miatt a többi podon tartósan 50% fölé menne a CPU terhelés.
