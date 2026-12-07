# Annotation quality audit · 2026-11-30

**Verdict: useful as raw model-generated material, but too inconsistent to treat as a clean final dataset or evaluation ground truth.** All eight sampled rows passed the existing schema validator; visual and semantic review found four needing reannotation, three needing edits, and one broadly usable for exploratory retrieval. This is a small qualitative audit, not a dataset-wide accuracy estimate.

## Sampling and review method

At a snapshot of 5,087 successful generated rows, shuffled with seed 20261130 and selected four static images and four GIFs from eight distinct packages. The selection did not target known failures. The frozen candidate IDs and sampled original rows are preserved in data/quality_audit_20261130/candidate-ids.json and sample.json. The sampled IDs were reproduced from the frozen population.

Reviewed the exact PNG inputs sent to the model and compared OCR, visual description, reaction direction, emotion evidence, usage and all ten examples. Static previews are enlarged for legibility; GIFs show the exact five-frame input strips. This review was performed by the assistant, not by independent human annotators. Sparse GIF sampling can miss motion, but the model should not invent events absent from its input.

The audit covers structurally successful rows only. It does not assess failed requests, retrieval precision, public usage frequency or agreement between reviewers. Ambiguous expressions can support more than one reaction; unsupported specificity is flagged rather than replaced with an asserted single true intent.

## Findings

| Check | Observation in these eight samples |
| --- | --- |
| JSON/schema | 8/8 pass; structural validity does not establish semantic correctness |
| Exploratory retrieval | 1 broadly usable, with minor limitations |
| Edits needed | 3 |
| Reannotation needed | 4 |
| Static caption transcription | Both text-bearing static samples contain transcription problems; leading cropped text is uncertain |
| Material visual errors | 3: cheek squeezing, invented tears, legs on desktop |
| Emotion evidence | Unsupported dominance, fatigue or embarrassment tags recur |
| Ten examples | Every row has ten strings, but semantic duplicates, literal appearance descriptions and image-error propagation remain |

The most damaging pattern is a wrong visual/OCR premise propagating into reaction intent, tags and ten examples. Increasing example count does not add independent evidence. The schema accepts textually distinct examples that are semantically near duplicates. The uncertainty field often discusses character identity while leaving consequential observation errors unacknowledged.

## Static sample overview

![Static sample contact sheet](C:/Users/KN/dccon-experiments/data/quality_audit_20261130/static-contact-sheet.jpg)

## 175289-7718444 · Reannotate

Package: 내가 쓰려고 만듦. Input: static image.

Generated OCR: ["대기 구만!"].

Generated visual description:

> 중년 남성이 두 손을 귀 옆에 대고 입을 크게 벌려 고함을 지르는 모습. 눈은 작게 뜨거나 감겨 있으며, 얼굴 근육이 긴장해 있다. 배경에는 다른 인물들이 흐릿하게 보인다.

Generated emotion labels: 짜증, 불평/불만.

Review:

- Generated OCR 대기 구만! is not faithful to the visible cropped ...끼구만! caption; leading cropped text should remain uncertain.
- Interprets its own questionable OCR as evidence of negative intent.
- Examples escalate to 닥쳐/꺼져/미쳤냐; intensity is not reliably established from this single frame.

Required next step: Manual OCR and intent review before regenerating examples.

All ten generated examples:

1. 야 제발 그 소리 좀 그만해라 진짜
2. 아니 그걸 왜 나한테 물어보냐고
3. 말도 안 되는 소리 작작 해라
4. 아 진짜 귀찮게 굴지 마라
5. 그런 말 할 거면 그냥 닥쳐
6. 아 몰라 진짜 짜증나니까 꺼져
7. 너 지금 진심으로 그런 거냐? 미쳤냐
8. 아 시끄러워! 제발 좀!
9. 그런 변명은 집어치워
10. 아 진짜 열받네 오늘

## 174452-7747989 · Edit

Package: 마노사바울퉁불퉁짭콘. Input: static image.

Generated OCR: ["마따고.."].

Generated visual description:

> 거친 선으로 그려진 캐릭터가 눈을 동그랗게 뜨고 입을 다문 채 정면을 응시하고 있다. 손가락으로 왼쪽 아래를 가리키고 있으며, 머리 위에는 붉은 글씨로 '마따고..'라는 문구가 적혀 있다.

Generated emotion labels: 어이없음, 짜증.

Review:

- Stylized 마따끄.. is transcribed as 마따고.. with no uncertainty.
- Mild exasperation is plausible; some examples escalate to direct hostility.
- Examples share a narrow complaint pattern and often lack distinct concrete contexts.

Required next step: Correct OCR, soften examples and diversify concrete contexts.

All ten generated examples:

1. 아니 그걸 왜 나한테 물어봐
2. 방금 그 소리 진짜 한 거임?
3. 내 말 안 들려? 눈앞에 있는데
4. 진짜 뻔뻔하다 너
5. 아니 진짜 기가 막혀
6. 그건 좀 아닌 거 알지?
7. 너 지금 진심이야?
8. 아니 진짜 열받네 ㅋㅋ
9. 말문이 막힌다 진짜
10. 그건 좀 아니지 않나?

## 176562-7694137 · Reannotate

Package: 놀러와요 뤼렘콘. Input: static image.

Generated OCR: [].

Generated visual description:

> 초록색과 흰색의 둥근 캐릭터가 검은색 리본과 하얀색 레이스 머리띠를 착용한 채, 사람의 손가락에 의해 볼이 찌부러진 상태로 들려 있다. 눈은 작게 점으로 표현되어 있으며 입은 작게 벌어져 있다.

Generated emotion labels: 아껴주는, 우쭐댐/무시함.

Review:

- Hand holds the body/waist, not squeezing the cheeks as described.
- Being held does not establish sender superiority or contempt; 우쭐댐/무시함 is unsupported.
- Cheek-touch examples inherit the observation error; 귀여워 죽겠네/귀여워 미치겠네 are near duplicates.

Required next step: Reannotate visual action; remove unsupported emotion and rewrite examples.

All ten generated examples:

1. 너 진짜 귀여워 죽겠네 ㅋㅋ
2. 볼 좀 만져보자
3. 이런 귀여운 건 내 손에 쏙
4. 너무 귀여워서 집어 올림
5. 볼빵 좀 찌부러뜨려야지
6. 내 손에서 못 빠져나와 ㅋㅋ
7. 너무 귀여워서 주무르고 싶어
8. 이런 귀여운 건 내 거
9. 볼 좀 잡아보자 ㅋㅋ
10. 너 진짜 귀여워 미치겠네

## 171686-6203565 · Usable for exploratory retrieval

Package: 개인용치지직임티. Input: static image.

Generated OCR: [].

Generated visual description:

> 보라색 유령 모양의 캐릭터가 그려져 있다. 머리 왼쪽 위에는 노란색 왕관이 있으며, 두 눈은 흰색 타원형으로 동공이 보이지 않는다. 입은 붉은색으로 크게 벌어져 있어 비명을 지르거나 경악하는 듯한 표정을 짓고 있다.

Generated emotion labels: 경악, 당황/난처, 놀람.

Review:

- Crowned purple ghost with white eyes and open mouth supports broad shock/surprise.
- Some generic examples and fear-specific wording still need review before treating as ground truth.

Required next step: Keep for exploratory retrieval; optional example tightening.

All ten generated examples:

1. 아니 이거 진짜야?
2. 갑자기 왜 그래 ㅋㅋ
3. 나 방금 소름 돋았어
4. 이게 무슨 소리야
5. 진짜 예상 못 했어
6. 헐 대박
7. 나 지금 멘탈 나갔어
8. 갑자기 등골이 서늘해진다
9. 이건 좀 무섭다
10. 갑자기 왜 이렇게 됐지

## 170728-7401707 · Reannotate

Package: 말랑토글 올테콘2. Input: GIF five-frame strip.

![Model input](C:/Users/KN/dccon-experiments/data/quality_audit_20261130/170728-7401707.png)

Generated OCR: [].

Generated visual description:

> 흰색 머리의 캐릭터가 등장한다. 0%와 25% 구간에서는 눈이 붉게 변하고 눈물 자국이 보이며, 손으로 입을 가린 채 고개를 숙이고 있다. 50%부터 100% 구간에서는 머리 위에 주황색 느낌표들이 연속으로 나타나고, 캐릭터의 입이 크게 벌어져 웃는 표정으로 변한다.

Generated emotion labels: 당황/난처, 어이없음.

Review:

- Sampled frames show a thinking/uncertain pose, dots and later exclamation marks; visible tears are absent.
- Red eye coloration is present across the frames, not evidence of becoming bloodshot.
- Examples about crying then laughing derive from invented tears; thinking/sudden realization is an alternative interpretation.

Required next step: Describe observed changes without tears or a definite emotional narrative; regenerate tags/examples.

All ten generated examples:

1. 아니 진짜 이거 실화냐 ㅋㅋㅋㅋ
2. 나 방금 완전 멘탈 나갔다가 다시 돌아옴
3. 이런 상황 처음이라 당황해서 울 뻔했잖아
4. 와 진짜 어이없어서 웃음 터짐 ㅋㅋ
5. 갑자기 이런 일이 생기니까 멍 때림
6. 나 지금 표정 관리 안 돼서 난리 났다
7. 이건 진짜 예상 못 했지 ㅋㅋㅋ
8. 아니 왜 하필 나한테 이런 일이...
9. 진짜 기가 막혀서 말이 안 나온다
10. 나 방금 울다가 웃음 터진 거 비밀이야

## 139837-4325205 · Edit

Package: 치지직 콘. Input: GIF five-frame strip.

![Model input](C:/Users/KN/dccon-experiments/data/quality_audit_20261130/139837-4325205.png)

Generated OCR: ["제발", "제발제발", "제발제발제발"].

Generated visual description:

> 검은 테두리의 흰색 말풍선 모양 캐릭터가 보인다. 눈은 '>'와 '<' 기호처럼 찌푸려져 있고, 입은 작고 둥글게 벌어져 있다. 이마에는 굵은 선으로 된 식은땀이나 긴장 표시가 그려져 있다. 캐릭터의 몸통이 좌우로 흔들리거나 상하로 움직이는 애니메이션의 일부로 보이며, 배경에는 '제발'이라는 글자가 반복되어 겹쳐져 있다.

Generated emotion labels: 불안/걱정, 힘듦/지침.

Review:

- 제발 is correctly captured; repeated concatenated OCR variants should be consolidated.
- Anxiety/pleading is plausible; fatigue is not established by 제발 or the motion alone.
- 제발 나 안 죽었어 is awkward as a request; 살려줘 examples are near duplicates.

Required next step: Keep pleading intent; remove weak fatigue tag and rewrite outliers.

All ten generated examples:

1. 제발 이번 판만 살려줘
2. 오빠 제발 나 좀 도와줘
3. 제발 그 말 취소해줘
4. 제발 밥만 사줘
5. 제발 나 좀 살려주세요
6. 제발 그거 하나만 더 먹자
7. 제발 나 안 죽었어
8. 제발 나 좀 믿어봐
9. 제발 나 좀 데리러 와
10. 제발 나 좀 살려줘

## 171367-6223160 · Edit

Package: 밤우 스피키콘 2. Input: GIF five-frame strip.

![Model input](C:/Users/KN/dccon-experiments/data/quality_audit_20261130/171367-6223160.png)

Generated OCR: [].

Generated visual description:

> 흰색과 보라색 계열의 수녀복(또는 성직자 복장)을 입은 캐릭터의 얼굴이 클로즈업되어 있다. 눈이 크고 동공이 갈색 계열이며, 볼에 분홍색 홍조가 있다. 0%와 100% 구간에서는 눈이 작고 입이 작게 벌어져 있으며, 25% 구간에서는 눈이 가늘어지고 입꼬리가 올라간 미소를 짓는다. 50%와 75% 구간에서는 눈이 가장 크게 확대되고 반짝이는 하이라이트가 강조되며, 입은 작게 오므린 형태(ㅇ자 또는 ㅅ자 형태)를 하고 있다. 전체적으로 눈을 크게 뜨고 반짝이는 표정으로 변했다가 다시 돌아오는 루프 동작을 보인다.

Generated emotion labels: 기쁨, 신기함/관심, 부끄러움.

Review:

- Eye/face enlargement is observed, but the 25% sample does not show narrowed eyes as claimed.
- Persistent cheek color does not independently establish embarrassment or a response to praise.
- 칭찬 고마워요 and 나도 데려가줘 introduce gratitude/pleading not clearly supported by the observed expression.

Required next step: Correct timeline and keep only grounded wonder/interest examples.

All ten generated examples:

1. 아 진짜? 대박이다
2. 너무 귀엽다 ㅠㅠ
3. 헐 잘한다
4. 나도 갖고 싶다
5. 칭찬 고마워요
6. 이건 좀 반칙이다
7. 눈에서 하트 나옴
8. 와 진짜 멋지다
9. 나도 데려가줘
10. 너무 예뻐서 심쿵

## 176232-7502967 · Reannotate

Package: TS 말포이 움짤콘. Input: GIF five-frame strip.

![Model input](C:/Users/KN/dccon-experiments/data/quality_audit_20261130/176232-7502967.png)

Generated OCR: [].

Generated visual description:

> 검은색 스타킹과 구두를 신은 다리 두 개가 책상 위에 올려져 있다. 배경에는 촛불과 두루마리, 책들이 놓인 나무 책상이 보이며, 의자 등받이에는 문장이 새겨진 녹색 가운이 걸려 있다. 다리는 처음에는 무릎을 세운 자세에서 점차 뻗으며 발끝을 위로 들어 올리는 동작을 취한다.

Generated emotion labels: 편안/쾌적, 우쭐댐/무시함.

Review:

- The frames show legs viewed from above near a desk and then crossing/position changes; legs resting on the desktop are not shown.
- Superiority and specific study/work/rest context are inferred rather than observed.
- Examples explicitly describe legs on a desk, lying down or fatigue; several inherit missing evidence.

Required next step: Reannotate posture and movement, abstain on weak emotion, regenerate sender-intent examples.

All ten generated examples:

1. 나 지금 완전 책상 위에 다리 올리고 쉬는 중 ㅋㅋ
2. 공부하기 싫어서 그냥 누워있음
3. 드디어 과제 끝났다... 이제 좀 쉬자
4. 너무 심심해서 다리나 까딱거리고 있어
5. 오늘 하루 종일 책상에만 있다가 이제야 숨 좀 돌린다
6. 나 지금 완전 여유 부리는 중
7. 공부하기 싫어... 그냥 누워서 천장만 보고 있음
8. 시험 끝났으니 다리 뻗고 쉬는 중 ㅋㅋ
9. 나 지금 완전 게으름 피우는 중
10. 너무 피곤해서 그냥 누워서 멍 때리고 있어

## Implications for the final dataset

Keep the current output labeled unreviewed/synthetic. Preserve raw responses, prompts and source hashes. Do not use these tags as emotion ground truth or the examples as a clean evaluation corpus.

The audit supports adding review gates for (1) uncertain/low-resolution OCR, (2) direct evidence for each object/action before writing usage interpretations, (3) optional emotion abstention instead of assigning feelings from character design or generic posture, and (4) semantic diversity and sender-intent consistency across examples. Several examples also violate the instruction to avoid describing appearance or movements literally.

A later independent, larger review should score OCR, observations, tags and example relevance separately and report uncertainty before claiming an overall accuracy rate. GIF review should distinguish character appearance from temporal changes.

The running batch was left unchanged and continued during the audit. No generated rows were silently corrected or replaced. Review judgments are stored separately in data/quality_audit_20261130/audit.json and can be revisited.
