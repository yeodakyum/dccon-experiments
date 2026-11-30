# Thinking 활성화 비교 시험

사용자 요청에 따라 기존 thinking 비활성화 결과는 `data/strata_1000_v1/`에 보관했다. `ARCHIVE.json`에는 보관 시점과 4,144개 파일의 SHA-256이 있으며, 성공한 이미지 793개와 실패 56개를 보존했다. 재실행 코드가 ARCHIVE.json이 있는 출력 폴더를 거부하도록 했다. 기존 파일이나 손상된 summary를 덮어쓰지 않았다.

1,000장 전체를 thinking으로 재생성하도록 준비했지만, 사용자의 후속 요청에 따라 **먼저 3개만 시험**한다. 1,000장 새 배치는 아직 실행하지 않았다.

## 설정

설치된 Strata의 `control/serve/frontend.py`에서 확인한 Qwen 계열 추론 수준은 다음과 같다.

| API reasoning_effort | 모델 템플릿 값 |
| --- | --- |
| low | low |
| medium | medium |
| high | xhigh |

`enable_thinking=false`는 추론을 끈다. 이번 요청은 `chat_template_kwargs.enable_thinking=true`, `reasoning_effort=high`다. 모델 ID는 `iq3_s`이며 API 표시 이름은 Qwen3.8-Flash-Next IQ3_S다. 출력 한도는 추론과 최종 답변을 위한 여유를 두어 12,000토큰으로 늘렸고 요청 타임아웃은 900초다. temperature=0, stream=false를 유지했다. 실제 추론 여부는 응답의 usage.completion_tokens_details.reasoning_tokens와 응답 메타데이터로 확인한다. 설정 전송만으로 활성화가 검증됐다고 판단하지 않는다.

이전 세 이미지 `176298-7724086`, `176766-7703327`, `175767-7764287`를 같은 순서로 사용한다. 정지 이미지는 흰 배경 PNG로 변환하고 GIF는 다섯 프레임 스트립으로 보낸다. 이전 시험과 이미지 ID 및 프롬프트 템플릿은 같지만 정지 이미지 전처리 설명·추론 설정·출력 한도가 달라, 엄밀하게 한 변수만 바꾼 통제 실험은 아니다. 원본 응답과 최종 JSON을 보존하고 예문 중복·감정 근거·관찰 오류를 점검한다.

```powershell
.\.venv\Scripts\python.exe experiments/tagging/strata_batch.py --count 3 --output data/strata_thinking_smoke_v1 --selection-from data/final_sample_v2/run.json --thinking --reasoning-effort high --max-tokens 12000 --run
```

추론 수준은 `--reasoning-effort low`, `medium`, `high`로 바꿀 수 있다. 설정별로 출력 폴더를 분리해야 한다. 기본값은 thinking 활성화, high, 12,000토큰이다.

시험 결과는 `data/strata_thinking_smoke_v1/`의 dataset.jsonl, summary.json, requests/, responses/에 있다. 재시도 요청의 정확한 프롬프트와 설정도 requests/에 저장한다. 생성 데이터는 검수 전 초안이다. 추론 수준이 높다고 자동으로 정답이 되는 것은 아니므로 실제 출력을 확인한다.

전체 1,000장용 준비 파일은 `data/strata_1000_thinking_v1/run.json`에 있다. 이전 1,000장과 동일한 selection을 고정했으며, 이번 3개 결과를 검토한 뒤 사용자의 후속 지시에 따라 실행한다.

## high 3개 실행 결과

3개 모두 첫 시도에서 구조 검사를 통과했고 예문 30개를 저장했다. 응답의 reasoning_tokens가 모두 0보다 커 thinking 실제 적용을 확인했다. 내부 추론 전문 대신 토큰 수와 최종 출력만 여기 요약한다.

| ID | 시간 | 추론 토큰 | 시각·의미 검토 |
| --- | ---: | ---: | --- |
| 176298-7724086 | 98.53 s | 2823 | 자막 반복과 인물 정체 추측은 줄었으나 예문 의미가 비슷함 |
| 176766-7703327 | 116.55 s | 4141 | 얼굴이 사라진다는 오류 수정; 범용 예문과 눈 묘사는 검수 필요 |
| 175767-7764287 | 205.62 s | 8209 | RAM을 여전히 지폐로 오인; 결제·돈 예문으로 이어져 품질 불합격 |

총 약 7분, 장당 평균 약 140초였다. 이 3개 평균을 단순 환산하면 1,000장에 약 39시간이지만 매우 작은 표본이고 이미지별 추론 길이·기기 부하가 달라 실제 예상으로 확정할 수 없다. low/medium은 아직 측정하지 않았다. thinking을 high로 켰다고 관찰 오류가 해결되지는 않았으며, RAM 사례는 재발했다. 품질 메모는 quality-review.json에 보존했다. 전체 1,000장 새 배치는 실행하지 않았다.

## low 동일 이미지 3개 비교

사용자 요청으로 같은 이미지·기본 프롬프트·전처리·출력 한도·temperature를 유지하고 reasoning_effort만 high에서 low로 바꿨다. 모델 내부 추론 내용은 여기에 인용하지 않고 응답의 토큰 수와 최종 출력만 검토했다.

```powershell
.\.venv\Scripts\python.exe experiments/tagging/strata_batch.py --count 3 --output data/strata_thinking_low_smoke_v1 --selection-from data/final_sample_v2/run.json --thinking --reasoning-effort low --max-tokens 12000 --run
```

| ID | low 시간(재시도 포함) | high 시간 | low 시도 수 | low 최종 응답 추론 토큰 |
| --- | ---: | ---: | ---: | ---: |
| 176298-7724086 | 101.73 s | 98.53 s | 2 | 2323 |
| 176766-7703327 | 67.72 s | 116.55 s | 1 | 2646 |
| 175767-7764287 | 58.94 s | 205.62 s | 1 | 2172 |

low는 총 228.39초, 평균 76.13초였고 high 평균 140.23초보다 총 경과 시간이 약 45.7% 짧았다. 첫 이미지의 low 첫 응답은 사용 맥락 4개로 검증에 실패해 다시 요청했으며, 최종 응답 추론 토큰 2,323개 외에 실패 응답 1,043개도 사용했다. 나머지 두 이미지는 첫 시도에서 통과했다. 3개 모두 실제 추론 토큰이 0보다 컸다.

3개와 예문 30개를 저장했다. 원본 데이터는 data/strata_thinking_low_smoke_v1/dataset.jsonl, 구조 검증 이력은 requests/·responses/·records/, 비교 및 품질 메모는 quality-review.json에 있다. 첫 콘의 배제 표현이 비슷하게 반복되며 GIF의 세부 묘사도 검수가 필요하다. RAM 사례는 low에서도 여전히 지폐로 오인하여 돈 관련 예문을 만들었다. 속도는 줄었지만 이 사례의 의미 오류는 해결되지 않았다. 표본이 3개이고 재시도와 기기 상태의 영향이 있으므로 전체 데이터셋의 정확도나 처리량으로 일반화하지 않는다. 전체 1,000장 재실행은 아직 시작하지 않았다. 기존 보관본과 high 결과를 덮어쓰지 않았다.
