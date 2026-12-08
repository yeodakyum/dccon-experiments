# SLM 스티커 추천: 현재 상태와 남은 일

2026-12-08 기준입니다. 이전 판(12-07)은 Mac에서 돌리는 계획이었고, 지금은 전부 GPU 서버(`snu-gpu`)에서 돕니다.

## 끝난 것

| 항목 | 상태 |
|---|---|
| 채팅 데모 (`experiments/chat/index.html`, `experiments/scripts/chat_server.py`) | 서버에서 실제 모델로 동작 확인. 방식 1(`features`)과 방식 2(`pick`) |
| SLM 서빙 | llama.cpp Docker 이미지, Qwen3.5-4B Q8_0, 생각 끄기, JSON 스키마 강제. `experiments/chat/serve.sh up` |
| 임베더 | BGE-M3, mE5-large, Qwen3-Embedding-0.6B 세 종. `EMBEDDER=...`로 선택하며 임베더마다 레코드 색인 하나 |
| 최종 비교 실험 | 무작위, 답장만 임베딩, 대화 맥락 임베딩, 생성 질의 + 임베딩, 생성 질의 + 임베딩 + SLM 선택, 그리고 추가 조건(대화 맥락 임베딩 + SLM 선택) |
| 평가 | 스티커 이미지를 보는 모델 판정자 2명이 Good/Neutral/Bad로 블라인드 평가. 결과는 `experiments/results/chat/final-results.json` |
| 블로그 | `README.md`(영어), `README.ko.md`(한국어), 그림은 `docs/blog/make_figures.py`로 생성 |

## 서버 상태

2026-12-08에 실험을 마친 뒤 `snu-gpu`의 내 계정을 비웠습니다. Docker 이미지와 컨테이너, 사용자 Docker 데몬, 프로젝트 폴더, 모델 캐시(`/mnt/main/nsu102/hf`), 레코드 색인이 모두 없습니다. 다시 돌리려면 `experiments/README.md`의 Setup부터 해야 합니다(사용자 Docker 데몬 시작, 이미지 빌드, 모델 다운로드, 임베더마다 레코드 색인 생성 약 30분).

## 다시 돌리는 방법

```bash
# 서버: 데모 띄우기 (임베더는 bge-m3, me5-large, qwen3-emb-0.6b 중 하나)
EMBEDDER=bge-m3 bash experiments/chat/serve.sh up
# Mac: 터널을 연 뒤 http://127.0.0.1:8000 접속
ssh -N -L 8000:127.0.0.1:18000 snu-gpu

# 서버(채팅 컨테이너 안): 대화 파일을 보내고 응답 저장
python3 experiments/chat/run_cases.py experiments/chat/test-cases.jsonl --modes reply,context,pick,generate
# Mac: 평가 시트 생성 → 판정 → 채점 → 그림
python experiments/chat/evaluate.py sheets test
python experiments/chat/evaluate.py score
python docs/blog/make_figures.py
```

자세한 설명은 `experiments/README.md`의 "SLM chat demo and the final comparison" 절에 있습니다.

## 남은 일

1. **사람 평가.** 최종 비교의 평점은 모델 판정입니다. 같은 시트(`runs/chat/sheets/`, `data/kakao/rating/sheets/`)를 사람이 평가해 `ratings-<이름>.<번호>.json`으로 저장하면 `evaluate.py score`가 판정자로 함께 집계합니다.
2. **카카오 표본 검수.** 맥락 의존 대화 40개는 선별 모델의 라벨만 있고 사람이 확인하지 않았습니다.
3. **PDF와 LaTeX.** `docs/final/final-blog-structure.tex`와 `docs/submission/read-the-room.pdf`는 최종 실험 전의 제출본입니다. 결과를 반영하려면 XeLaTeX로 다시 빌드해야 합니다.
4. **발표 영상 링크.** README의 "Video or audio" 줄이 비어 있습니다.

## 지켜야 할 것

- KakaoChatData 원문은 `data/kakao/` 밖으로 내보내지 않습니다. 카카오 표본의 응답, 시트, 판정 이유는 모두 `data/kakao/` 아래에 있고 커밋하지 않습니다.
- SLM과 임베더는 Mac에서 돌리지 않습니다.
