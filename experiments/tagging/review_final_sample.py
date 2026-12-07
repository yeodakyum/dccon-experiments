"""Revise the same three samples with explicit visual review feedback."""
import base64
import hashlib
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen

from build_final_sample import BASE, OUT, dump, utc, validate
from tag_stickers import write_atomic

FEEDBACK = {
    '176298-7724086': '검토: 읽히는 자막은 넌 나가라~다. 예문의 내 눈앞에서 사라져/내 시야에서 사라져는 같은 뜻이다. 내 친구가 아니야/내 인생에서 퇴장해는 장난에 비해 관계 단절로 과하다. 야 이거 다 내 거야는 퇴장 의도와 다르다. 친구 사이 가벼운 퇴장 농담의 서로 다른 구체적 계기(스포일러, 아재개그, 게임 자랑 등)로 예문을 작성하라. 실존 인물 이름은 쓰지 마라. 문구와 표정만으로 신남을 확정하지 마라.',
    '176766-7703327': '검토: 파란 모자를 쓴 남성이 입술을 내밀고 고개를 옆으로 돌리지만 마지막에도 얼굴은 화면에 남아 있다. 정면 시야에서 사라진다는 서술은 부정확하다. 나 오늘 좀 피곤해/나 좀 쉴게는 이 이미지가 직접 뒷받침하지 않는 지침·휴식 맥락이다. 난감함·불만·실망 같은 관찰 가능한 반응에 맞는 구체적 계기를 섞고 의미가 겹치는 예문을 줄여라. 감정은 단정하지 말고 모호함을 기록하라. 작은 로고 글씨를 확실하게 읽지 못하면 uncertain에 적어라.',
    '175767-7764287': '검토: 손에 든 것은 지폐가 아니라 RAM 메모리 모듈이다. 자막 ALL RAM BELONGS TO THE PEOPLE가 보인다. 돈을 뿌린다/지갑을 연다는 해석과 그 예문은 폐기하라. 자원이나 메모리를 모두에게 돌리자는 문구에 맞춰 게임 자원·컴퓨터 메모리·공동 작업 등의 서로 다른 계기에서 분배/공유를 말하는 자연스러운 예문을 작성하라. 인민을 위해라는 문구의 단순 변형 10개로 채우지 마라. 과시나 무시 감정은 근거가 부족하면 비워라. 실존 인물 이름·정체는 추정하지 마라.'
}

FINDINGS = {
    '176298-7724086': ['수정 요청 후에도 관계 단절 수준의 예문이 남음: 내 인생에서 퇴장해 / 너는 내 친구가 아니야.', '내 시야에서 사라져 / 내 눈앞에서 사라져가 의미상 중복.', '당황/난처 태그의 근거가 웃는 표정이라는 설명과 맞지 않음.', '엄지를 치켜세운다는 손동작 묘사는 작은 원본에서 명확히 확인하기 어려움.'],
    '176766-7703327': ['마지막 표본에도 얼굴이 보이므로 정면 시야에서 사라진다는 서술은 부정확.', '피곤해 / 쉴게 예문은 직접 관찰되지 않은 휴식 맥락.', '에휴 같은 범용 단문이 포함되어 맥락 다양성이 부족.'],
    '175767-7764287': ['지폐를 RAM으로 고쳤으나 동일 분배 문구의 단순 변형이 다수.', '자원 공유 의도를 우쭐댐/무시함 감정으로 연결한 근거가 약함.', '정지 이미지에서 실제로 뿌리는 동작이라고 확정할 수 없음.']
}


def main():
    rows = [json.loads(s) for s in (OUT / 'annotations.jsonl').read_text(encoding='utf-8').splitlines()]
    target = OUT / 'reviewed_drafts'
    target.mkdir(exist_ok=True)
    final = []
    for row in rows:
        key = row['id']
        checkpoint = target / (key + '.json')
        if checkpoint.exists():
            revised = json.loads(checkpoint.read_text(encoding='utf-8'))
        else:
            image_path = OUT / row['generation']['input_path']
            image = image_path.read_bytes()
            mime = {'.png':'image/png','.gif':'image/gif','.jpg':'image/jpeg','.webp':'image/webp'}[image_path.suffix]
            prompt = row['generation']['prompt'].split('\n前回の出力の検証エラー:')[0]
            prompt += '\n\n시각 검토 피드백(관찰 대상의 실제 이미지와 대조해 반영):\n' + FEEDBACK[key]
            prompt += '\n이전 초안:\n' + json.dumps({k:row[k] for k in ('image_text','visual','reactions','emotions','usage','examples','uncertain')},ensure_ascii=False)
            prompt += '\n전체 JSON을 다시 작성하라. 새 예문 10개는 의미가 다른 구체적 계기를 담고 위 필드 형식을 지켜라.'
            started = time.monotonic()
            attempts = []
            for i in range(3):
                body = {'model':'iq3_s','temperature':0,'max_tokens':3000,'stream':False,'chat_template_kwargs':{'enable_thinking':False}, 'messages':[{'role':'user','content':[{'type':'text','text':prompt},{'type':'image_url','image_url':{'url':'data:'+mime+';base64,'+base64.b64encode(image).decode()}}]}]}
                dump(target / (key + '.attempt' + str(i+1) + '.request.json'), {'prompt':prompt,'input_path':str(image_path),'input_sha256':hashlib.sha256(image).hexdigest(),'settings':{k:v for k,v in body.items() if k!='messages'}})
                with urlopen(Request(BASE+'/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'}),timeout=300) as response:
                    result = json.load(response)
                dump(target / (key + '.attempt' + str(i+1) + '.response.json'),result)
                try:
                    if result['choices'][0]['finish_reason']!='stop':
                        raise ValueError('Incomplete response')
                    a = json.loads(result['choices'][0]['message']['content'])
                    validate(a)
                    attempts.append({'attempt':i+1,'validation':'passed'})
                    break
                except (ValueError,KeyError,TypeError) as error:
                    attempts.append({'attempt':i+1,'validation':str(error)})
                    if i==2:
                        raise
                    prompt += '\n검증 실패를 수정하라: '+str(error)
            revised = {**row, **a, 'kote_emotions':[e['label'] for e in a['emotions']], 'review_status':'model_revised_after_visual_feedback', 'revision':{'feedback':FEEDBACK[key],'feedback_source':'assistant_visual_review','prompt':prompt,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'seconds':round(time.monotonic()-started,2),'completed_at':utc(),'attempts':attempts,'usage':result.get('usage'),'human_reviewed':False}}
            dump(checkpoint,revised)
        validate(revised)
        revised['review_status'] = 'assistant_reviewed_needs_revision'
        revised['quality'] = {'release_ready':False, 'reviewer':'assistant_visual_review', 'human_reviewed':False, 'issues':FINDINGS[key]}
        final.append(revised)
        write_atomic(OUT / 'dataset.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in final))
        print(key, revised['revision']['seconds'], flush=True)
    dump(OUT / 'dataset-summary.json',{'complete':len(final)==3,'count':len(final),'examples':sum(len(r['examples']) for r in final),'release_ready':False,'needs_revision':len(final),'status':'pilot_draft_not_human_ground_truth','updated_at':utc()})


if __name__=='__main__':
    main()
