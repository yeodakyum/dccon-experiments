# SLM 스티커 추천 채팅 데모: 앞으로 할 일

2026-12-07 16:08 기준입니다.

## 만들고 있는 것

대화를 입력하면 Qwen3.5-4B(SLM)를 쓰는 두 방식의 스티커 추천을 나란히 보여 주는 채팅 화면입니다. 전부 이 Mac에서 돌고 유료 API 호출은 없습니다.

| | 방식 1 (`features`) | 방식 2 (`pick`) |
|---|---|---|
| SLM이 하는 일 | 대화에 맞는 스티커를 상상하고, 스티커 주석과 같은 구조의 레코드를 쓴다 | 검색된 후보 10개 중 하나를 고른다 |
| 검색에 넣는 글 | SLM이 쓴 레코드 | 대화 글 그대로 |
| 추천되는 스티커 | 검색 1위 | SLM이 고른 후보 |

두 방식은 같은 인덱스를 검색합니다. 인덱스는 스티커 6,504개의 주석 레코드를 각각 글 하나로 만들어 bge-m3로 임베딩한 것입니다.

임베딩에 들어가는 레코드 필드는 `usage`(`sender_intent`, `suitable_contexts`, `avoid_contexts`, `tone`), `reactions`, `emotions`, `examples`, `image_text`, `visual`입니다. `kote_emotions`는 모든 주석에서 `emotions`의 label과 같아 따로 넣지 않았습니다. id, 이미지 경로, `source`, `generation` 같은 필드는 스티커의 쓰임과 관계가 없어 넣지 않았습니다.

## 지금 상태

| 항목 | 상태 |
|---|---|
| 화면 `experiments/chat/index.html` | 작성 완료. 가짜 서버로만 확인했다 |
| 서버 `experiments/scripts/chat_server.py` | 작성 완료. 실제 모델과 연결해 돌린 적은 없다 |
| Qwen3.5-4B 모델 파일(3.03GB) | 받는 중. 약 2.1GB 받았다 |
| 레코드 인덱스 | 만드는 중. 6,504개 중 1,600개, 16:30쯤 끝난다 |

## 할 일

1. 모델 다운로드와 인덱스 생성이 끝났는지 확인한다. 인덱스 파일은 `runs/embeddings/strata-2026-11-30/bge-m3/record-<해시>.npy`이다.
2. llama-server를 띄우고 `--check`로 두 방식을 한 번씩 돌린다. Qwen3.5-4B에서 JSON 구조 강제와 생각 끄기가 실제로 되는지는 이때 처음 확인된다.
3. 지어낸 테스트 대화 9개로 SLM이 쓴 레코드를 읽고 프롬프트를 고친다. 확인할 것은 세 가지다.
   - 프롬프트에 넣은 예시 레코드를 그대로 베끼지 않는가.
   - 앞 대화를 반영하는가. 같은 "와 대단하다"가 취업 소식 뒤에서는 축하로, 자랑이 이어진 뒤에서는 비꼼으로 갈려야 한다.
   - 방식 1이 한 번에 몇 초 걸리는가. SLM이 약 500토큰을 쓰므로 10~20초로 예상한다.
4. 방식 2에서 대화 글로 찾은 상위 10개에 쓸 만한 후보가 들어 있는지 본다. 상위 10개가 나쁘면 SLM이 고를 것이 없다.
5. 채팅 서버를 띄우고 브라우저에서 실제 화면을 확인한다. 스티커 이미지, 두 카드, 오류 표시, 한글 입력 중 Enter 동작을 본다.
6. 결과와 실행 방법을 정리해 알린다.

## 실행 방법

저장소 루트에서 실행합니다. 이 Mac에서 필요한 패키지가 모두 있는 파이썬은 conda base입니다.

```bash
# 1) SLM 서버. 모델이 없으면 3GB를 받는다.
llama-server -hf ggml-org/Qwen3.5-4B-GGUF:Q4_K_M --no-mmproj --reasoning off \
  --host 127.0.0.1 --port 8081 -c 8192 -np 2 --alias qwen3.5-4b

# 2) 채팅 서버. 인덱스가 없으면 먼저 만든다(약 30분). 그다음 http://127.0.0.1:8000 을 연다.
/opt/homebrew/Caskroom/miniconda/base/bin/python experiments/scripts/chat_server.py

# 두 방식을 대화 하나로 한 번씩 돌려 보는 점검
/opt/homebrew/Caskroom/miniconda/base/bin/python experiments/scripts/chat_server.py --check
```

## 결정이 필요한 것

- **임베딩에 넣을 필드.** 지금은 레코드 전체를 넣는다. 걱정되는 필드가 셋 있다.
  - `visual`과 `evidence`: SLM은 그림을 볼 수 없어 지어내서 쓴다.
  - `avoid_contexts`: "쓰면 안 되는 상황"인데 임베딩에서는 그 상황을 말하는 대화와 오히려 가까워질 수 있다.
  - 3번과 4번 결과를 보고 빼자고 제안할 수 있다. `chat_server.py`의 `record_text` 함수만 고치면 되고, 인덱스는 다음 실행 때 다시 만들어진다(약 30분).
- **커밋.** `experiments/chat/index.html`, `experiments/scripts/chat_server.py`, `experiments/scripts/filter_kakao.py`, `experiments/handoff-kakao-filter.md`, 이 파일이 모두 커밋되지 않았다.

## 알아둘 점

- 서버에서 만든 기존 임베딩(`examples.npy`)과 이 Mac에서 다시 계산한 벡터가 조금 다르다. 예시 200개에서 코사인이 평균 0.9945, 최소 0.9156이었다. Mac의 GPU와 CPU 결과는 서로 같다. 원인은 확인하지 않았다. 새 인덱스는 스티커와 질의를 모두 이 Mac에서 계산하므로 영향이 없다.
- 대화 글을 기존 예시 메시지 인덱스에 넣는 검색은 대화 한 건에서 관계없는 스티커가 나왔다. 그래서 방식 2도 레코드 인덱스를 쓰게 했다. 레코드 인덱스가 더 나은지는 4번에서 확인한다.
- 검색 보고서를 공유하려고 띄운 ngrok과 `http.server 8765`가 아직 켜져 있다. 끄려면 `pkill ngrok; pkill -f "http.server 8765"`를 실행한다.

## 이 데모 밖에 남아 있는 일

- Kakao 후보 7,638개 줄이기. 방법을 정해야 한다. 후보만 Haiku로 한 번 더 판정하면 약 6달러로 추정하고, 사람이 직접 보려면 `strong` 753개부터 본다. `strong`만 쓸지 `weak`도 쓸지도 정해야 한다. 자세한 내용은 `experiments/handoff-kakao-filter.md`에 있다.
- 이미지 임베딩 조건 D/E, 사람 평가 규모, 판정 모델, plan과 블로그 글 갱신은 아직 손대지 않았다.
