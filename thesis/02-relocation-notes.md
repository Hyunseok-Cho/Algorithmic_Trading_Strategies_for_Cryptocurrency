# Chapter 2 재배치 보존 기록

2026-12-07 수정. 아래 원문은 수정 전 02.tex에서 그대로 보존했다. 이 파일은 LaTeX 빌드에 포함되지 않는다. Chapter 3–6은 이번 작업에서 수정하지 않았으며, 아래 내용은 해당 장 집필 시 통합할 대기 자료다. 기존 파일·장 순서·학교 서식은 유지했다.

## Chapter 3: 평가 지표와 회계 규약

- PnL 공식: slippage가 체결가에 반영된 경우 중복 차감하지 않도록 수정하고, gross/net 필드와 펀딩 부호를 구현과 대조한다.
- 변동성·Sharpe: 시간별 수익률, 연 8760기간, 무위험수익률 변환을 명시한다.
- MDD: 초기 자본과 봉 마감 equity 기준을 명시한다.
- 평균 이익/평균 손실, 계획 TP/SL, initial-risk R multiple을 구분한다.
- 무거래·분모 0·관측 부족의 null 조건을 정리한다.

### 기존 PnL 설명 (원본 136–156행)

```tex
The net profit of a trading strategy can be expressed
as:

\begin{equation}
    P_{\mathrm{net}} =
    P_{\mathrm{gross}}
    - C_{\mathrm{fees}}
    - C_{\mathrm{execution}}
    - C_{\mathrm{funding}}
    \label{eq:net_profit}
\end{equation}

where $P_{\mathrm{gross}}$ denotes gross trading
profit before the specified costs,
$C_{\mathrm{fees}}$ represents trading fees,
$C_{\mathrm{execution}}$ represents execution-related
costs, and $C_{\mathrm{funding}}$ represents net
funding costs.

Net funding costs may be negative when funding
payments are received rather than paid.
```

### 기존 Performance and Risk Metrics (원본 633–859행)

```tex
\subsection{Performance and Risk Metrics}

The evaluation of trading strategies requires
multiple performance metrics because profitability
alone does not provide sufficient information
about the financial risk associated with a
strategy.

A strategy generating high returns may also
experience substantial losses, high volatility
or inconsistent trading performance.

Previous studies have employed various profitability
and risk-related metrics to evaluate technical
trading strategies in cryptocurrency markets
\cite{bib:resta2020,bib:hudson2021,bib:deprez2024}.

The following metrics provide complementary
perspectives for evaluating trading strategies.


\subsubsection{Return on Investment (ROI)}

Return on Investment measures the percentage
change in portfolio equity relative to its
initial value.

\begin{equation}
    ROI =
    \frac{E_T-E_0}{E_0}\times100\%
    \label{eq:roi}
\end{equation}

where $E_0$ denotes initial portfolio equity
and $E_T$ denotes final portfolio equity.

This expression assumes that no additional
capital is deposited or withdrawn during
the evaluation period.

A positive ROI indicates an increase in portfolio
value, whereas a negative ROI indicates a loss.


\subsubsection{Volatility}

Volatility measures the variability of portfolio
returns over the evaluation period.

The periodic portfolio return is defined as:

\begin{equation}
    r_t =
    \frac{E_t-E_{t-1}}{E_{t-1}}
\end{equation}

The sample standard deviation of returns is
calculated as:

\begin{equation}
    \sigma_r =
    \sqrt{
        \frac{1}{N-1}
        \sum_{t=1}^{N}(r_t-\overline{r})^2
    }
    \label{eq:volatility}
\end{equation}

where $N$ represents the number of return
observations and $\overline{r}$ represents
their arithmetic mean.

Higher volatility indicates greater variability
in portfolio performance, although it does not
distinguish between positive and negative
return fluctuations.


\subsubsection{Sharpe Ratio}

The Sharpe Ratio measures the mean excess return
of an investment relative to the standard
deviation of that excess return
\cite{bib:sharpe1994}.

Let the periodic excess return be defined as:

\begin{equation}
    d_t = r_t-r_{f,t}
\end{equation}

where $r_{f,t}$ denotes the corresponding
risk-free return.

The periodic Sharpe Ratio is calculated as:

\begin{equation}
    SR = \frac{\overline{d}}{\sigma_d}
    \label{eq:sharpe}
\end{equation}

where $\overline{d}$ represents the mean excess
return and $\sigma_d$ represents the standard
deviation of excess returns.

A conventional annualized approximation is:

\begin{equation}
    SR_{\mathrm{annual}} =
    \sqrt{A}\frac{\overline{d}}{\sigma_d}
\end{equation}

where $A$ denotes the number of return
observations per year.

This annualization relies on assumptions concerning
the statistical properties of periodic returns,
including the absence of substantial serial
correlation.

A higher Sharpe Ratio generally indicates better
risk-adjusted performance when strategies are
evaluated using consistent assumptions.


\subsubsection{Maximum Drawdown (MDD)}

Maximum Drawdown measures the largest percentage
decline in portfolio equity from a previous
historical peak.

The running maximum portfolio equity is defined as:

\begin{equation}
    H_t = \max_{0\leq i\leq t}E_i
\end{equation}

The drawdown at time $t$ is calculated as:

\begin{equation}
    DD_t = \frac{H_t-E_t}{H_t}
\end{equation}

Maximum Drawdown is therefore expressed as:

\begin{equation}
    MDD =
    \max_{0\leq t\leq T}(DD_t)\times100\%
    \label{eq:mdd}
\end{equation}

A higher Maximum Drawdown indicates that the
strategy experienced a larger decline from
a previous equity peak.

Drawdown analysis has been employed in previous
studies to evaluate the downside risk associated
with technical trading strategies
\cite{bib:hudson2021,bib:deprez2024}.


\subsubsection{Win Rate}

Win Rate represents the percentage of completed
trades that generate positive net profit.

\begin{equation}
    WR =
    \frac{N_{\mathrm{win}}}{N_{\mathrm{closed}}}
    \times100\%
    \label{eq:win_rate}
\end{equation}

where $N_{\mathrm{win}}$ denotes the number
of profitable trades and $N_{\mathrm{closed}}$
denotes the total number of completed trades.

A high Win Rate does not necessarily indicate
high profitability because the magnitude of
individual profits and losses must also be
considered.


\subsubsection{Reward-to-Risk Ratio}

The realized Reward-to-Risk Ratio compares
the average net profit of winning trades
with the absolute average net loss of
losing trades.

\begin{equation}
    RR =
    \frac{\overline{P}_{\mathrm{win}}}
    {|\overline{P}_{\mathrm{loss}}|}
    \label{eq:reward_risk}
\end{equation}

A ratio greater than one indicates that the
average winning trade is larger than the
average losing trade.

This realized metric describes historical
trading outcomes and should be distinguished
from a predefined reward-to-risk ratio based
on intended take-profit and stop-loss levels.


\subsubsection{Number of Trades}

The number of completed trades provides
information about the trading activity of
a strategy.

Strategies generating a large number of trades
may be more sensitive to transaction costs,
whereas strategies generating relatively few
trades provide fewer observations for evaluating
trading consistency.

Consequently, the number of trades should be
interpreted together with profitability and
risk-related metrics.

Metrics with zero denominators or insufficient
observations should be treated as undefined
rather than assigned misleading numerical
values.
```

## Chapter 4: Output components

위 지표를 실제 summary.json, CSV, Excel 필드에 연결하고 N/A 표시 방식을 설명한다. 지표 수식은 Chapter 3을 참조한다. 기존 02.tex에 별도의 출력 파일 설명은 없으므로 원문 이동이 아니라 추후 작성 대상이다.

## Chapter 5: 지표 구현 및 전략 설계

RSI의 flat-history 50 규약과 실제 38/70 임계값, EMA SMA seed, 첫 산출 시점, crossover와 상태 조건, middle-band 청산, 버전별 변경과 노출 조정을 실제 코드에 근거해 설명한다. 아래 선행연구 관련 문장은 참고 관계를 원문과 대조한 후 구체화한다.

```tex
Their research provides motivation for investigating
different Bollinger Bands-based configurations,
although the specific rules adopted in this thesis
are not necessarily identical to those presented
in their study.
```

## Chapter 6: 실험 조건과 한계

BTC 1시간봉, 시장·방향·레버리지 지원 범위와 설정 목록, 실제 기간·비용·펀딩·benchmark 조건을 명시한다. 개발 표본 내 선택, 불균등한 grid 크기, OHLC 체결·청산 모델 한계와 표본 밖 미평가를 구분한다. 현재 02.tex에는 수치 결과나 새 실험 완료 주장을 추가하지 않았다.

## 본문 밖으로 분리한 학교 템플릿 예시 (원본 1120–1148행)

서식 정의가 아닌 작성 안내·무관한 예시 내용이다.

```tex
\begin{itemize}
\item  problem analysis
\item state of the art, problem statement
\item  literature research (all sources in the thesis have to be referenced \cite{bib:article,bib:book,bib:conference,bib:internet})
\item description of existing solutions (also scientific ones, if the problem is scientifically researched), algorithms,  location of the thesis in the scientific domain
\end{itemize}



Mathematical formulae  
\begin{align}
y = \frac{\partial x}{\partial t}
\end{align}
and single math symbols $x$ and $y$ are typeset in the mathematical mode.


%\begin{Definition}\label{def:definition}
body of the definitions
%\end{Definition}
%
%\begin{Theorem}[optional name]\label{t:theorem}
%body of the theorem
%\end{Theorem}
%
%\begin{Example}[optional name]\label{ex:example}
%body of the example
%\end{Example}

%%%%%%%%%%%%%%%%%%%%%%%%
```

## 문헌 확인 범위

문헌의 반복 소개를 2.5절로 통합하고, 확인되지 않은 구체적 숫자·수익률·특정 규칙은 본문에서 제외했다. 기존 BibTeX 키와 파일은 변경하지 않았다. 아래는 이번 수정 시 확인한 초록·출판 페이지·기관 저장소 자료이며, 모든 원문과 서지 정보의 완전한 검증을 의미하지 않는다.

- Salkar: https://scispace.com/papers/algorithmic-trading-using-technical-indicators-3p6ddk8tzb (초록; 2차 제공처)
- Nagaria: https://hds.hebis.de/fuas/EBSCO/Search?lookfor=Nagaria%2C+A&type=author (제목·서지 식별만 확인; 세부 Bollinger 규칙 주장은 제외)
- Resta: https://www.mdpi.com/2227-9091/8/2/44
- Hudson: https://centaur.reading.ac.uk/85715/8/Hudson-Urquhart2019_Article_TechnicalTradingAndCryptocurre.pdf
- Zatwarnicki: https://pmc.ncbi.nlm.nih.gov/articles/PMC9920669/
- Svogun: https://www.sciencedirect.com/science/article/pii/S1042443122000816
- Deprez: https://backoffice.biblio.ugent.be/download/01HY3C3S169G1N6QNYR55NZMFB/01HY60XZGZYHNQ6188MSVJT0SG
- Cheng: https://arxiv.org/abs/2102.04591

Gerritsen은 기존 초안의 일반적인 연구 주제만 유지했고 세부 규칙 목록·성과 주장은 제외했다. Wilder·Bollinger 도서 원문 및 Bailey 원문 전체는 이번에 새로 대조하지 않았다. 최종 문헌 검토 시 서지 저자명과 각 인용 근거를 추가 확인한다.
