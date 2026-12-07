# 추론 없이 1,000장 표본의 나머지 처리

2026-11-27 사용자의 후속 지시로 thinking 비교 시험을 마치고, 기존 1,000장 중 성공하지 않은 **207장**을 추론 없이 생성한다. 이전에 실패한 56장과 종료 전 처리하지 못한 151장이다. 전체 8천 장을 새로 시작하거나 이미 성공한 793장을 다시 생성하는 실행이 아니다.

기존 `data/strata_1000_v1/`는 ARCHIVE.json과 원본 결과를 그대로 보존하고 읽기만 한다. high/low 시험 결과도 별도 폴더에 유지한다. 남은 표본은 원래 run.json의 selection에서 구조 검증을 통과한 793개 체크포인트의 ID를 제외해 고정했다. 207개는 정지 이미지 117개와 GIF 90개이며 98개 패키지를 포함한다. 시작 시 로컬에 없는 이미지는 135개이며 공개 스냅샷에서 원본 해시를 확인해 내려받는다.

## 모델·설정

- 로컬 Strata API, 모델 ID `iq3_s` / Qwen3.8-Flash-Next IQ3_S
- `chat_template_kwargs.enable_thinking=false`, `reasoning_effort=none`
- `temperature=0`, `max_tokens=3000`, `stream=false`
- 기존 배치와 같은 프롬프트 템플릿 및 전처리: 정지 PNG·GIF 5프레임 스트립
- 콘당 주석·감정 태그·사용 맥락·합성 한국어 채팅 예문 10개
- 한 장씩 순차 처리, 최대 3회 시도, 최종 실패 격리

정확한 초기 프롬프트는 run.json, 시도별 최종 프롬프트·입력 해시·설정은 requests/, 원본 응답은 responses/에 저장한다. `none`을 명시해 서버의 공유 추론 설정을 요청에서 비활성화한다. 실제 응답의 reasoning_tokens도 확인한다. 생성 결과는 검수 전 초안이며 release_ready=false다.

## 저장 위치와 합본

새 실행 폴더는 `data/strata_1000_no_thinking_remaining_v1/`이다.

| 파일 | 내용 |
| --- | --- |
| remaining-selection.json | 남은 207장과 선정 근거, 기존 run.json 해시 |
| run.json | 새 실행 설정과 고정 표본 |
| dataset.jsonl | 이번에 새로 성공한 행만 저장 |
| summary.json | 이번 207장의 진행률·성공·실패 |
| combined-dataset.jsonl | 기존 793개 성공 행 + 이번 성공 행 |
| combined-summary.json | 원래 1,000장 기준 성공 수·남은 수·실패 수 |
| records/, failures/ | 새 성공/실패 체크포인트 |
| stdout.log, stderr.log | 백그라운드 실행 로그 |

합본은 매 항목 처리 후 갱신한다. 합본의 `artifact_root`는 합본 파일이 있는 폴더 기준으로 각 행의 생성 아티팩트가 저장된 디렉터리를 가리킨다. 원본 행을 덮어쓰지 않고 복사한 행에 출처 경로만 추가한다. generation의 request_file, response_file, input_path는 해당 artifact_root를 기준으로 해석한다. image_path는 계속 data/week/ 기준이다. 기존 체크포인트 중 일부는 generation.input_path가 없을 수 있다.

## 실행과 재개

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe experiments/tagging/strata_batch.py --count 207 --output data/strata_1000_no_thinking_remaining_v1 --selection-from data/strata_1000_no_thinking_remaining_v1/remaining-selection.json --baseline-run data/strata_1000_v1 --no-thinking --max-tokens 3000 --run
```

실제 실행은 숨김 백그라운드 프로세스로 시작한다. 같은 명령으로 재개하면 이번 출력 폴더의 성공/최종 실패 체크포인트를 재사용하고 미처리 항목만 진행한다. 이번에도 최종 실패한 이미지는 자동 무한 재시도하지 않는다. STOP 파일을 새 출력 폴더에 만들면 현재 항목 처리 후 중단한다.

이전 배치 속도로 약 1~2시간이 예상되지만, 남은 표본에는 이전 형식 검증 실패 항목이 포함되어 재시도 때문에 더 걸릴 수 있다. 완료 시에는 성공과 실패를 따로 확인한다. 처리 완료를 사람 검수 통과로 해석하지 않는다.
