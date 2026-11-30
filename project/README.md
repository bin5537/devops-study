# 방명록 (Guestbook) — DevOps 프로젝트

DevOps 수업에서 6주차부터 만들어 온 방명록 앱을, **로컬 도커 → docker-compose → 쿠버네티스 → CI → GitOps** 한 파이프라인으로 완주한 기록입니다.
Flask 방명록이며, Redis 에 글을 저장하고, 쿠버네티스에서 Pod 가 죽어도 자동으로 다시 뜨게(자가치유) 했습니다.
10~13주차의 실행 결과는 **GitHub Actions 클라우드 러너에서 실제로 실행**해 로그로 남겼습니다. (로그: [logs/](logs/))

## 1. 아키텍처

```
브라우저 ──▶ nginx (:8080 · 로드밸런서) ──▶ web × N (Flask) ──▶ Redis (저장소)
                                   쿠버네티스에서는 ─ Deployment(web) ─▶ Service ─▶ Redis
```

- **web** : Flask 앱 — 글 남기기 · 방문자 수 · JSON API(`/api/entries`) · 헬스체크(`/healthz`, `/readyz`)
- **Redis** : 방명록 글 저장 (없으면 메모리 모드로 동작)
- **nginx / Service** : web 여러 개 앞에서 요청을 분배 — 요청마다 다른 Pod/컨테이너가 응답
- 설정(제목 · 색 · 비밀번호)은 전부 **환경변수로 주입** — ConfigMap(일반 설정) · Secret(비밀번호)

## 2. 기술 스택

| 영역 | 사용 |
|---|---|
| 애플리케이션 | Python 3.12 · Flask |
| 저장소 | Redis |
| 컨테이너 | Docker · Dockerfile · docker-compose |
| 오케스트레이션 | Kubernetes (minikube / kind) — ConfigMap · Secret · Probe · Deployment · Service |
| CI | GitHub Actions (ruff 린트 · unittest · 이미지 빌드 · GHCR 푸시) |
| CD · GitOps | Argo CD (auto-sync · prune · selfHeal) |
| 레지스트리 | ghcr.io |

## 3. 폴더 구성

```
project/
├── guestbook/
│   ├── app.py, Dockerfile, requirements.txt, templates/   # 앱
│   ├── tests/test_app.py                                  # 단위 테스트(/healthz, 글 등록·조회)
│   └── k8s/                                               # 11주차 매니페스트
│       ├── configmap.yaml   secret.yaml   redis.yaml
│       └── deployment.yaml  service.yaml                  # liveness/readiness 프로브 포함
├── argocd-application.yaml                                # 13주차 ArgoCD Application
├── logs/                                                  # 실제 실행 로그(아래 4번)
└── README.md
.github/workflows/
├── build.yml           # 12주차 CI
├── k8s-verify.yml      # 11주차 배포·자가치유 실제 실행
└── gitops-verify.yml   # 13주차 ArgoCD 실제 실행
```

## 4. 실행 결과 (GitHub Actions 에서 실제 실행)

> 모든 로그는 캡처가 아니라 실제 러너의 출력입니다. 전체 로그는 [logs/](logs/) 참고.

### (A) CI — 린트 · 테스트 · 이미지 빌드 · GHCR 푸시 · 12주차
`build.yml` · [run 로그](https://github.com/bin5537/devops-study/actions/runs/46476114011)

```
$ ruff check . --select=E9,F
All checks passed!
$ python -m unittest discover -s tests -v
test_add_and_read (test_app.GuestbookTest.test_add_and_read) ... ok
test_health      (test_app.GuestbookTest.test_health)      ... ok
Ran 2 tests in 0.083s
OK
→ 검사·테스트 통과 → docker buildx build → ghcr.io/bin5537/devops-study/guestbook 게시
```

### (B) 쿠버네티스 배포 · 설정 · 상태점검 · 자가치유 · 11주차
`k8s-verify.yml` (kind v1.31) · [run 로그](https://github.com/bin5537/devops-study/actions/runs/46476112070)

**Secret 은 암호화가 아니라 인코딩 — base64 로 되돌리면 평문이 그대로**
```
$ kubectl get secret guestbook-secret -o jsonpath='{.data.REDIS_PASSWORD}'
ZGV2b3BzMTIzNA==
$ ... | base64 -d
devops1234
```

**ConfigMap/Secret 주입이 실제로 먹힌 증거 — 메모리 모드가 아니라 Redis 에 붙음**
```
$ kubectl logs -l app=guestbook | grep Redis
[INFO] Redis 연결 성공: redis:6379
```

**프로브** (선언한 그대로 적용됨)
```
Liveness:   http-get http://:5000/healthz  delay=5s period=10s failureThreshold=3
Readiness:  http-get http://:5000/readyz   delay=3s period=5s
```

**자가치유 — Pod 하나를 지우면 ReplicaSet 이 곧장 새 Pod 를 만든다**
```
$ kubectl delete pod guestbook-69bc97665f-48z4s
--- t=0s ---  48z4s Terminating │ p9dkc ContainerCreating │ zsff9 Running
--- t=2s ---  p9dkc Running (컨테이너 기동)
--- t=6s ---  p9dkc 1/1 Running  → 교체 Pod 까지 Ready 2/2 복구
```
→ 새 Pod 가 **2초 만에 Running**, readiness(Redis 확인)까지 포함해 **6초 만에 Ready 2/2** 로 복구.
이름이 다른 새 Pod(`p9dkc`)로 교체되었으므로, 지운 그 Pod 가 살아난 게 아니라 **플랫폼이 선언한 상태(2개)를 다시 맞춘** 것.

### (C) GitOps — Argo CD 가 Git 을 보고 클러스터를 맞춘다 · 13주차
`gitops-verify.yml` · [run 로그](https://github.com/bin5537/devops-study/actions/runs/46476991864)

```
t=10s  sync=Synced   health=Progressing
t=15s  sync=Synced   health=Healthy
$ kubectl get application -n argocd
NAME        SYNC     HEALTH
guestbook   Synced   Healthy
$ kubectl get deploy,svc        # ArgoCD 가 Git 만 보고 직접 만든 것들
deployment.apps/guestbook  2/2   │ deployment.apps/redis  1/1
service/guestbook (ClusterIP)    │ service/redis (ClusterIP)
```

**selfHeal — 손으로 바꾸면 Git 의 상태로 되돌린다**
```
>>> 손으로 5개로 스케일 (드리프트 유발) → 직후 Pod 개수: 5
t=3s  spec.replicas=5
t=6s  spec.replicas=2   → ArgoCD selfHeal 이 Git 값(2)으로 되돌림
```

## 5. 실행 방법 (처음 받는 사람도 실행할 수 있도록)

### A. docker-compose — web 3개 + nginx + Redis
```bash
cd project/guestbook
cp .env.example .env            # REDIS_PASSWORD 설정 (없으면 메모리 모드)
docker compose up -d --build --scale web=3
curl localhost:8080
```

### B. 쿠버네티스 (minikube / kind)
```bash
minikube start --driver=docker                 # 또는 kind create cluster
kubectl apply -f project/guestbook/k8s/configmap.yaml
kubectl apply -f project/guestbook/k8s/secret.yaml
kubectl apply -f project/guestbook/k8s/redis.yaml       # 먼저 띄우고
kubectl rollout status deployment/redis
kubectl apply -f project/guestbook/k8s/deployment.yaml  # 그 다음 앱
kubectl apply -f project/guestbook/k8s/service.yaml
kubectl port-forward deployment/guestbook 8080:5000
```

### C. GitOps (Argo CD)
```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl apply -f project/argocd-application.yaml        # 이 저장소를 지켜보며 자동 동기화
```

## 6. 배포 흐름 (완성)

```
코드 push ──▶ GitHub Actions(린트·테스트·빌드) ──▶ ghcr.io ──▶ Argo CD(Git 과 동기화) ──▶ 쿠버네티스
```

## 7. 트러블슈팅 기록

### 7-1. 컨테이너가 죽어도 복구되지 않던 문제 (compose)
- **증상** : docker-compose 로 web 3개를 띄우고 하나를 `docker stop` 하니 그대로 `Exited`. restart 정책·replicas 로도 멈춘 것은 다시 켜지지 않음.
- **확인** : `docker compose ps` 로 `web-2  Exited (137)` 확인, `curl /healthz` 로 살아있는 두 개만 번갈아 응답.
- **원인** : docker-compose 에는 "web 은 항상 3개"라는 원하는 상태를 계속 지켜보는 주체가 없음. 사람이 `up` 을 다시 쳐야 복구됨.
- **조치** : 5초마다 개수를 세서 모자라면 다시 맞추는 감시 스크립트 `keep-web3.sh` 작성 → 자동 복구.
- **배운 점** : 감시 스크립트 자신이 멈추면 복구하지 못함(단일 장애점, SPOF). → 쿠버네티스는 이 "원하는 상태 유지"를 플랫폼이 내장(컨트롤 루프). 위 4-(B)에서 **새 Pod 를 2초 만에** 만들어 냄.

### 7-2. 방명록 Pod 가 계속 Ready 가 안 되던 문제 (k8s)
- **증상** : ConfigMap/Secret/redis/deployment 를 한꺼번에 적용하니 방명록 Pod 가 `0/1`, readiness 실패가 계속됨.
- **확인** : `kubectl logs` 에 `[WARN] Redis 연결 실패 → 메모리 모드`. 앱은 시작 때 Redis 에 한 번만 붙는데, 그 시점에 redis 가 아직 준비 전이라 메모리 모드로 떨어졌고 `/readyz` 가 503.
- **원인** : 적용 순서. redis 가 뜨기 전에 web 이 먼저 떠서 연결에 실패.
- **조치** : (1) `k8s-verify` 에서는 redis 를 먼저 `apply` 하고 `rollout status` 로 준비를 기다린 뒤 web 을 적용. (2) ArgoCD 에서는 매니페스트에 `argocd.argoproj.io/sync-wave` 주석으로 redis(0) → web(1) 순서를 선언.
- **결과** : `[INFO] Redis 연결 성공: redis:6379` — 메모리가 아니라 Redis 저장소로 정상 동작.

## 8. 핵심 비교 — 감시 스크립트 vs 쿠버네티스

| 항목 | 감시 스크립트 (compose) | 쿠버네티스 (Deployment) |
|---|---|---|
| 복구 주체 | 내가 만든 셸 스크립트 | 플랫폼 내장(컨트롤 루프) |
| 감시자가 멈추면 | 복구 안 됨 — 단일 장애점(SPOF) | 해당 없음 |
| 복구까지 | 사람이 다시 칠 때까지 | 새 Pod 2초 Running · 6초 Ready(실측) |
| 관리 방식 | 명령을 직접 반복 | 원하는 상태를 선언하면 유지 |
