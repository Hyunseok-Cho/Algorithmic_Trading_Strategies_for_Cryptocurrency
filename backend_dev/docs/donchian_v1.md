# 돈치안 채널 돌파 V1

개발 전략 ID는 `donchian`, 버전은 `v1`이다. 기존 backend 레지스트리 대신
`backend_dev/run_backtest.py`로 실행한다.

## 지표와 매매 규칙

- 상단 = 기간 내 최고 고가, 하단 = 기간 내 최저 저가, 중앙 = (상단+하단)/2.
- `donchian_channel(bars)`는 전달받은 모든 봉을 계산에 포함한다.
  전략은 현재 신호 봉을 제외한 직전 봉들만 전달한다.
- 기본 `entry_period=20`, `exit_period=10`, 준비 봉은 두 기간 중 최댓값이다.
- 무포지션: 현재 종가 > 직전 20봉 최고 고가이면 Long 진입.
  현재 종가 < 직전 20봉 최저 저가이면 Short 진입.
- Long 보유: 종가 < 직전 10봉 최저 저가이면 전량 청산.
- Short 보유: 종가 > 직전 10봉 최고 고가이면 전량 청산.
- 경계값과 같은 종가, 장중 꼬리만 돌파한 경우에는 주문하지 않는다.
- 종가 확인 후 다음 봉 시가에 체결한다. 비용·슬리피지는 엔진에서 적용한다.
- long_only / short_only / long_short를 지원하며 현물은 long_only만 사용한다.
- 보유 중에는 청산만 판단한다. 청산 신호에서 즉시 반전하지 않으며 추가 매수도 없다.
  청산 체결 봉의 종가부터 다시 진입을 판단한다.
- 별도의 교차 조건은 없다. 무포지션 상태에서 종가가 당시 채널 밖이면 진입할 수 있다.
- 고정 SL/TP, 필터, 재진입 잠금은 없다. 선물 청산과 기간 말 강제 청산은 엔진 규칙이다.
- 준비 구간에는 주문하지 않고, 같은 봉이나 과거 봉의 재호출도 주문하지 않는다.
  각 실험마다 새 전략 객체를 사용한다.

## 비교용 설정

`config/donchian/v1/`에 BTC 1h 설정 16개를 제공한다.
현물 Long only 1개와 선물 3방향 × 1~5배 15개다.
기간은 2024-01-02 00:00부터 2026-11-01 00:00 UTC까지(종료 제외),
초기 자본 1,000 USDT, 배분 100%, 슬리피지 5bps다.
현물 편도 수수료 0.1%, 선물 0.05%를 적용한다.
선물은 isolated, assume_zero 펀딩이며 기존 엔진의 OHLC 청산 근사를 사용한다.
실험 비용은 비교용 가정이며 거래소의 실제 비용을 보장하지 않는다.

## 실행

아래 명령은 저장소 루트에서 실행한다. `--config`는 backend_dev 기준 경로다.

```powershell
# 설정 확인: DB 접근 없음
backend/.venv/Scripts/python.exe backend_dev/run_backtest.py --config config/donchian/v1/btc_spot_1h_long_only_1x.yaml --check

# 저장된 데이터로 현물 백테스트
backend/.venv/Scripts/python.exe backend_dev/run_backtest.py --config config/donchian/v1/btc_spot_1h_long_only_1x.yaml

# 저장된 데이터로 선물 양방향 1배 백테스트
backend/.venv/Scripts/python.exe backend_dev/run_backtest.py --config config/donchian/v1/btc_perpetual_1h_long_short_1x.yaml

# 합성 데이터 테스트
backend/.venv/Scripts/python.exe -m pytest -c backend_dev/pytest.ini backend_dev/tests/test_donchian_v1.py -q
```

데이터베이스는 읽기만 하며 자동 수집·마이그레이션을 수행하지 않는다.
보고서는 기존 개발 실행기의 `backend_dev/reports`에 생성한다.
20/10은 V1 비교 기준이며 최적 파라미터나 수익성을 의미하지 않는다.
