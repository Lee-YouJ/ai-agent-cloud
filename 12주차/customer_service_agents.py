"""
12주차 과제: 에이전트 간 통신 패턴 구현
=========================================

시나리오:
  고객 서비스 에이전트가 고객 문의를 받는다.
  - 일반 문의 → 자체 처리
  - 기술적 문의 → 기술 지원 에이전트에게 전달 (대화 맥락 포함)

Step 1: 패턴 선택 이유
  → "핸드오프(Handoff) + 맥락 전달(Context Passing)" 패턴을 사용한다.
  기술 에이전트가 고객과의 대화 전체 맥락이 필요하므로,
  단순 함수 호출(call)이 아닌 대화 히스토리를 함께 넘기는 방식이 필요하다.
  이는 call_agent.py의 구조(agent_run + 메모리 전달)를 실제로 구현한 것이다.

실행: python customer_service_agents.py
"""

import ollama

MODEL = "qwen2.5-coder:7b"

# ─────────────────────────────────────────────────────────────
# Step 1: 에이전트 역할 정의
# ─────────────────────────────────────────────────────────────

CUSTOMER_AGENT_SYSTEM = """당신은 고객 서비스 에이전트입니다.
고객의 문의를 받아 다음 기준으로 처리합니다:
- 일반 문의(배송, 반품, 결제, 계정 등): 직접 답변합니다.
- 기술적 문의(오류, 설치, 설정, 버그, 기술 스펙 등): "기술지원팀에 연결합니다"라고 안내합니다.

답변 형식:
TYPE: GENERAL 또는 TECHNICAL
RESPONSE: (고객에게 전달할 답변)"""

TECH_AGENT_SYSTEM = """당신은 기술 지원 전문 에이전트입니다.
고객 서비스 에이전트로부터 기술 문의와 함께 지금까지의 고객 대화 맥락을 전달받습니다.
전달받은 대화 맥락을 반드시 참고하여 고객의 상황에 맞는 정확한 기술 지원을 제공합니다.
전문적이고 단계별로 명확하게 안내해 주세요."""


# ─────────────────────────────────────────────────────────────
# Step 2: call_agent 도구 구현
# ─────────────────────────────────────────────────────────────

def call_agent(agent_name: str, task: str, conversation_history: list) -> dict:
    """
    다른 에이전트를 호출하여 특정 작업을 수행하게 한다.
    call_agent.py의 구조를 실제로 구현한 함수.

    Args:
        agent_name: 호출할 에이전트 이름 ("tech_support")
        task: 에이전트에게 넘길 작업 설명
        conversation_history: 고객과의 전체 대화 맥락 (핵심!)

    Returns:
        에이전트의 처리 결과 dict
    """
    agent_registry = {
        "tech_support": TECH_AGENT_SYSTEM,
    }

    if agent_name not in agent_registry:
        return {"success": False, "error": f"에이전트 '{agent_name}'을 찾을 수 없습니다"}

    system_prompt = agent_registry[agent_name]

    # 대화 맥락을 텍스트로 변환하여 전달
    context_text = "\n".join([
        f"[{msg['role'].upper()}]: {msg['content']}"
        for msg in conversation_history
    ])

    full_task = f"""
[고객과의 대화 맥락]
{context_text}

[처리 요청]
{task}
"""

    try:
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": full_task},
            ]
        )
        return {
            "success": True,
            "agent": agent_name,
            "result": response.message.content,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ─────────────────────────────────────────────────────────────
# Step 3: 고객 서비스 에이전트 (분류 + 라우팅)
# ─────────────────────────────────────────────────────────────

def customer_service_agent(user_message: str, conversation_history: list) -> str:
    """
    고객 문의를 받아 일반/기술 문의를 분류하고 처리한다.
    기술 문의의 경우 call_agent()를 통해 기술 에이전트로 핸드오프한다.
    """
    # 현재 메시지를 히스토리에 추가
    conversation_history.append({"role": "user", "content": user_message})

    # 고객 서비스 에이전트가 문의 분류
    response = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": CUSTOMER_AGENT_SYSTEM},
            {"role": "user", "content": user_message},
        ]
    )

    raw_response = response.message.content
    lines = raw_response.strip().split("\n")

    inquiry_type = "GENERAL"
    agent_response = raw_response

    for line in lines:
        if line.startswith("TYPE:"):
            inquiry_type = line.replace("TYPE:", "").strip()
        elif line.startswith("RESPONSE:"):
            agent_response = line.replace("RESPONSE:", "").strip()

    print(f"\n  [분류] {inquiry_type}")

    if "TECHNICAL" in inquiry_type:
        # 기술 문의: call_agent로 기술 지원 에이전트에 핸드오프 + 맥락 전달
        print("  [라우팅] 기술 지원 에이전트로 연결 중...")
        result = call_agent(
            agent_name="tech_support",
            task=f"고객이 다음 기술 문제로 도움을 요청했습니다: {user_message}",
            conversation_history=conversation_history,
        )
        if result["success"]:
            final_response = f"[기술지원팀] {result['result']}"
        else:
            final_response = f"기술지원팀 연결 실패: {result['error']}"
    else:
        # 일반 문의: 고객 서비스 에이전트가 직접 처리
        final_response = f"[고객서비스] {agent_response}"

    # 에이전트 응답을 히스토리에 추가
    conversation_history.append({"role": "assistant", "content": final_response})
    return final_response


# ─────────────────────────────────────────────────────────────
# 테스트 실행
# ─────────────────────────────────────────────────────────────

def run_test_scenario():
    print("=" * 60)
    print("고객 서비스 + 기술 지원 에이전트 시스템 테스트")
    print("=" * 60)

    # 하나의 고객 세션 - 대화 맥락이 누적됨
    conversation_history = []

    test_messages = [
        "안녕하세요, 지난주에 노트북을 주문했는데 배송이 언제 도착하나요?",
        "아 그렇군요. 그런데 노트북을 받았는데 Wi-Fi가 자꾸 끊깁니다. 어떻게 해야 하나요?",
    ]

    for i, message in enumerate(test_messages, 1):
        print(f"\n{'─' * 60}")
        print(f"[고객 문의 {i}] {message}")
        response = customer_service_agent(message, conversation_history)
        print(f"\n{response}")

    # 맥락 활용 확인
    print(f"\n{'=' * 60}")
    print("기술 에이전트가 대화 맥락을 활용했는지 확인")
    print(f"총 대화 턴 수: {len(conversation_history)}")
    print("\n[전체 대화 히스토리]")
    for msg in conversation_history:
        role = "고객" if msg["role"] == "user" else "에이전트"
        preview = msg["content"][:80].replace("\n", " ")
        print(f"  {role}: {preview}...")


def main():
    run_test_scenario()

    print(f"\n{'=' * 60}")
    print("추가 테스트: 순수 기술 문의 (맥락 전달 명시적 확인)")
    print("=" * 60)

    # 별도 세션: 기술 문의만 있는 경우
    history = [
        {"role": "user", "content": "앱을 설치하려고 합니다"},
        {"role": "assistant", "content": "어떤 운영체제를 사용하시나요?"},
        {"role": "user", "content": "Windows 11입니다"},
    ]

    print("\n[사전 대화 맥락]")
    for msg in history:
        print(f"  {'고객' if msg['role'] == 'user' else '에이전트'}: {msg['content']}")

    result = call_agent(
        agent_name="tech_support",
        task="앱 설치 중 'DLL not found' 오류가 발생합니다",
        conversation_history=history,
    )

    print(f"\n[기술 에이전트 응답]")
    if result["success"]:
        print(result["result"])
    else:
        print(f"오류: {result['error']}")

    print("\n맥락 활용 여부: 기술 에이전트가 'Windows 11' 맥락을 인지하고 답변했는지 확인하세요.")


if __name__ == "__main__":
    main()
