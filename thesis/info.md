# Thesis Writing – Supervisor Consultation Feedback

현재 작성 중인 Engineering Thesis는 암호화폐 시장에서 알고리즘 트레이딩 전략을 구현하고, 백테스팅을 통해 각 전략의 성능을 비교 및 분석하는 것을 목적으로 한다.

담당 교수님과의 consultation을 통해 다음과 같은 논문 작성 방향 및 수정 사항을 논의하였다. 앞으로 논문을 작성하거나 기존 내용을 수정할 때 아래의 지침을 반영해야 한다.

## 1. Introduction

- Introduction은 전체 논문의 작성이 완료된 이후 최종적으로 작성한다.
- 현재까지 작성한 Introduction은 삭제하지 않고 그대로 보존한다.
- 구현, 실험, 비교분석 및 결론 작성이 완료된 이후 실제 연구 내용과 결과를 기반으로 Introduction을 수정한다.
- 현 단계에서는 Introduction의 추가 작성 및 수정에 시간을 투자하지 않는다.

## 2. Problem Analysis

- 기존에 작성한 Problem Analysis를 기반으로 내용을 수정하고 보완한다.
- 특정 프로젝트의 구현 방식에 집중하기보다는 연구 분야에 대한 일반적인 관점(Generic Perspective)에서 설명한다.
- 알고리즘 트레이딩, 암호화폐 시장, 기술적 분석 및 백테스팅과 관련된 개념과 문제점을 설명한다.
- 단순히 논문의 분량을 늘리기 위한 불필요한 문장, 반복적인 설명 및 의미 없는 문장을 작성하지 않는다.
- 모든 문장은 해당 섹션의 목적과 관련성이 있어야 하며, 가독성과 정보 전달의 효율성을 고려한다.
- 필요한 경우 subsection, bullet points, tables, figures 및 charts를 활용하여 내용을 구조화한다.

## 3. Technical Indicators

- Technical Indicators에 대한 설명은 Problem Analysis에 유지한다.
- RSI, MACD, Bollinger Bands 등 연구에서 사용하는 인디케이터의 개념과 원리를 설명한다.
- 필요한 경우 수학적 공식, 그래프 및 표를 활용할 수 있다.
- 인디케이터에 대한 설명을 불필요하게 확장하지 않으며, 연구와 관련된 핵심 내용을 중심으로 작성한다.

## 4. Output Components and Evaluation Metrics

현재 Problem Analysis에 작성된 Output Components 및 성과 평가 지표에 대한 내용은 Chapter 3 또는 Chapter 4로 이동한다.

해당 요소에는 다음과 같은 지표들이 포함된다.

- Profit and Loss (PnL)
- Return on Investment (ROI)
- Volatility
- Risk Rate
- Sharpe Ratio
- Maximum Drawdown
- Win Rate
- Risk/Reward Ratio
- Number of Trades

기존에 작성한 내용을 완전히 삭제하지 않고 보존한 후, 적절한 챕터로 재배치한다.

해당 챕터에서는 각 평가 지표의 정의, 목적, 계산 방법 및 연구에서의 활용 방식 등을 보다 구체적으로 설명한다.

Chapter 3과 Chapter 4 중 어느 위치에 각 내용을 배치할지는 전체 논문의 구조와 내용의 연관성을 고려하여 결정한다.

## 5. References and Citations

참고문헌을 인용할 때 모든 reference 번호를 문장 마지막에 일괄적으로 배치하지 않는다.

- 하나의 문장 전체가 특정 참고문헌에 근거하는 경우 문장 마지막에 reference를 배치할 수 있다.
- 특정 개념, 용어, 구절 또는 주장에 대한 참고문헌인 경우 해당 내용과 가까운 위치에 reference를 배치한다.
- 하나의 문장에서 여러 참고문헌을 사용하는 경우 각각의 참고문헌이 뒷받침하는 내용에 맞추어 문장 중간에 배치한다.
- 독자가 어떤 참고문헌이 어떤 개념이나 주장을 뒷받침하는지 명확하게 구분할 수 있도록 작성한다.
- LaTeX의 citation 명령어를 활용하여 일관된 인용 형식을 유지한다.

단순히 reference 번호의 위치를 변경하는 것이 아니라, 인용 대상과 참고문헌 사이의 관계를 명확하게 만드는 것이 중요하다.

## 6. Chapter 3 – Requirements

본 논문의 주요 목적은 새로운 소프트웨어 제품이나 플랫폼 자체를 개발하는 것이 아니라, 알고리즘 트레이딩 전략의 성능을 비교하고 분석하는 것이다.

따라서 Chapter 3에서는 Functional Requirements보다 Non-functional Requirements에 상대적으로 더 높은 비중을 둔다.

### Functional Requirements

- 연구를 수행하기 위해 시스템이 제공해야 하는 필수 기능을 정의한다.
- 연구 목적과 직접적인 관련이 있는 기능을 중심으로 작성한다.
- 부수적인 소프트웨어 기능에 대한 설명을 불필요하게 확장하지 않는다.

### Non-functional Requirements

- 비교분석 결과의 정확성, 신뢰성 및 재현성을 확보하기 위한 요구사항을 중점적으로 고려한다.
- 각 전략을 일관된 조건에서 평가할 수 있도록 필요한 품질 요구사항을 정의한다.
- 연구 및 실험 결과의 타당성을 확보하는 데 필요한 요구사항을 중심으로 작성한다.

Functional Requirements를 생략하는 것이 아니라, 논문의 연구 목적에 맞게 두 요구사항의 비중을 조절한다.

## 7. Verification, Validation and Comparative Analysis

본 논문은 알고리즘 트레이딩 전략의 비교분석을 중심으로 하기 때문에, 후반부의 Verification, Validation 및 Comparative Analysis에서 상대적으로 많은 분량이 발생할 것으로 예상된다.

- 구현된 전략과 시스템의 정확성을 검증한다.
- 백테스팅 결과의 타당성을 평가한다.
- 각 전략의 성능 및 특성을 비교하고 분석한다.
- 비교 그래프, 차트, 테이블 등을 적극적으로 활용한다.
- 단순한 결과 제시뿐만 아니라 결과에 대한 분석과 해석을 포함한다.

따라서 Introduction, Problem Analysis 및 기타 초기 챕터에서 논문의 전체 분량을 확보하기 위해 불필요한 설명을 추가할 필요가 없다.

## 8. General Writing Guidelines

논문 전체를 작성할 때 다음 원칙을 적용한다.

- 학술적이고 명확한 영어를 사용한다.
- 불필요하게 복잡하거나 장황한 문장을 작성하지 않는다.
- 동일한 개념을 여러 챕터에서 반복적으로 설명하지 않는다.
- 각 챕터의 목적과 역할을 명확하게 구분한다.
- 단순한 분량 확보를 위한 문장을 작성하지 않는다.
- 필요한 경우 bullet points, tables, charts, figures 및 mathematical formulas를 사용한다.
- 논문의 핵심인 전략 비교분석, 실험 결과, Verification 및 Validation에 충분한 비중을 할당한다.
- 기존에 작성한 내용을 무조건 삭제하거나 전체적으로 재작성하지 않고, 필요한 부분을 수정하거나 적절한 챕터로 재배치한다.

## 9. Current Development and Writing Plan

교수님과의 consultation 내용을 반영하여 다음과 같은 순서로 작업을 진행할 예정이다.

1. 현재 프로젝트 코드 및 디렉토리 구조 검토
2. 병렬 개발 과정에서 분산된 인디케이터 및 전략 코드 리팩토링
3. 프로젝트 구조 정리 및 GitHub 업데이트
4. 기존 Problem Analysis 수정
5. Output Components 관련 내용 보존 및 재배치
6. Chapter 3의 Functional 및 Non-functional Requirements 작성
7. 최종 구현을 기반으로 시스템 및 전략 구현 설명 작성
8. Verification 및 Validation 수행
9. 백테스팅 실험 및 전략별 비교분석
10. Conclusion 작성
11. Introduction 최종 수정 및 작성
12. 전체 논문의 일관성, 참고문헌 및 가독성 검토

## 10. Instructions for AI-Assisted Thesis Writing

앞으로 논문 작성, 수정 및 리뷰를 지원할 때 위의 consultation 내용을 지속적으로 반영한다.

- 기존 논문의 구조와 작성된 내용을 우선적으로 검토한다.
- 교수님의 피드백과 충돌하는 방향으로 내용을 작성하지 않는다.
- 불필요한 내용을 추가하여 논문의 분량을 인위적으로 늘리지 않는다.
- 새로운 subsection이나 설명을 제안하는 경우 해당 내용이 필요한 이유를 설명한다.
- 실제 구현되지 않은 기능이나 수행하지 않은 실험을 완료된 것처럼 작성하지 않는다.
- 참고문헌의 내용과 연구 결과를 임의로 생성하지 않는다.
- 교수님과 합의한 사항과 AI가 추가적으로 제안하는 사항을 명확하게 구분한다.
- 논문 본문은 영어로 작성하고, 작성 및 수정 방향에 대한 설명과 검토를 위한 한국어 번역을 함께 제공한다.
- LaTeX 형식을 유지하고 기존 BibTeX 참고문헌 구조와의 일관성을 고려한다.

최종적으로 논문의 목적은 플랫폼의 기능적 복잡성을 강조하는 것이 아니라, 신뢰할 수 있는 실험 환경을 통해 알고리즘 트레이딩 전략의 성능을 체계적으로 비교하고 분석하는 것이다.