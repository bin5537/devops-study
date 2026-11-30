# 방명록 (Guestbook) — DevOps 프로젝트

DevOps 수업에서 6주차부터 만들어 온 방명록 앱을, 로컬 도커에서 쿠버네티스까지 올린 기록입니다.
Flask 로 만든 방명록이며, Redis 에 글을 저장하고, nginx 로드밸런서 뒤에서 여러 개의 web 컨테이너가 동작합니다.

## 1. 아키텍처

```
브라우저 ──▶ nginx (:8080 · 로드밸런서) ──▶ web × N (Flask) ──▶ Redis (저장소)
```

- **web** : Flask 앱 — 글 남기기 · 방문자 수 · JSON API(`/api/entries`) · 헬스체크(`/healthz`, `/readyz`)
- **Redis** : 방명록 글 저장 (없으면 메모리 모드로 동작)
- **nginx** : web 여러 개 앞에서 요청을 분배 — 요청마다 다른 컨테이너가 응답
- 설정(제목 · 색 · 비밀번호)은 전부 **환경변수로 주입** — 코드와 설정을 분리

쿠버네티스에서는 web 을 Deployment 로 올려, Pod 가 죽어도 자동으로 다시 뜨게(자가치유) 했습니다.

## 2. 기술 스택

| 영역 | 사용 |
|---|---|
| 애플리케이션 | Python 3.12 · Flask |
| 저장소 | Redis |
| 컨테이너 | Docker · Dockerfile · docker-compose |
| 오케스트레이션 | Kubernetes (minikube) |
| 로드밸런서 | nginx |
| 레지스트리 | ghcr.io |

## 3. 실행 방법 (처음 받는 사람도 실행할 수 있도록)

### A. docker-compose 로 실행 — web 3개 + nginx + Redis

```bash
cd week07/guestbook
cp .env.example .env            # REDIS_PASSWORD 를 설정
docker compose up -d --build --scale web=3
curl localhost:8080             # 방명록이 열립니다
```

### B. 쿠버네티스(minikube)로 실행

```bash
minikube start --driver=docker
minikube image load ghcr.io/bin5537/guestbook:v1
kubectl create deployment guestbook --image=ghcr.io/bin5537/guestbook:v1 --replicas=3
kubectl get pods                # Pod 3개가 Running 인지 확인
kubectl port-forward deployment/guestbook 8080:5000
```

## 4. 배포 절차

현재:

```
코드 작성 ──▶ docker build ──▶ ghcr.io 에 push ──▶ minikube image load ──▶ kubectl 배포
```

다음 단계(자동화 목표):

```
코드 push ──▶ GitHub Actions(빌드·테스트) ──▶ ghcr.io ──▶ ArgoCD(Git 과 동기화) ──▶ Kubernetes
```

## 5. 설정

- 환경변수로 주입: `APP_TITLE`, `THEME_COLOR`, `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, `PORT`
- 우선순위: 코드 기본값 < Dockerfile `ENV` < 실행 시 `-e` / compose `environment`
- 쿠버네티스에서는 일반 설정은 **ConfigMap**, 비밀번호는 **Secret** 으로 분리하는 것이 다음 단계

## 6. 트러블슈팅 기록

### 컨테이너가 죽어도 복구되지 않던 문제

- **증상** : docker-compose 로 web 3개를 띄우고 하나를 `docker stop` 하니 그대로 `exited`. restart 정책·replicas 로도 멈춘 것은 다시 켜지지 않음.
- **확인** : `docker compose ps` 로 `web-2  Exited (137)` 을 확인, `curl /healthz` 로 살아있는 두 개만 번갈아 응답하는 것을 확인.
- **원인** : docker-compose 에는 "web 은 항상 3개"라는 원하는 상태를 계속 지켜보는 주체가 없음. 사람이 `up` 을 다시 쳐야 복구됨.
- **조치** : 5초마다 개수를 세서 모자라면 다시 맞추는 감시 스크립트 `keep-web3.sh` 작성 → 자동 복구.
- **결과 · 배운 점** : 감시 스크립트 자신이 멈추면 복구하지 못함(단일 장애점, SPOF). 쿠버네티스는 이 "원하는 상태 유지"를 플랫폼이 내장(컨트롤 루프) — Pod 를 지워도 약 2초 만에 새 Pod 가 생성됨.
