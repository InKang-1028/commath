# Project 2-1: Naïve Bayes Outlier Detection

EL2001 Mathematical Foundation of Computer Science — Team `<팀 이름>` (`<팀원 A>`, `<팀원 B>`)

에너지 데이터(일별 기온·습도·전력)에서 이상치(label = 1)를 찾는 **가우시안 나이브 베이즈 분류기**를 외부 ML 라이브러리 없이 직접 구현했다.

## 실행 방법

```bash
python bayes.py -t training.csv -u testing.csv      # 최종 모델 (Python 표준 라이브러리만 사용)
python experiments.py                               # 특징 비교·튜닝·자동 특징 선택 (matplotlib 필요)
```

### 최종 결과 (testing.csv, 2022년 365일)

```
INFO:root:features: ['temp_range', 'discomfort']
INFO:root:threshold: 0.0
INFO:root:accuracy: 97.0%
INFO:root:precision: 91.0%
INFO:root:recall: 83.0%
```

F1 = 0.867. 47개 이상치 중 39개를 찾았고, 오탐은 4개다.

## 파일 구성

| 파일 | 내용 |
|---|---|
| `bayes.py` | `training()` / `predict()` 구현 (스켈레톤 기반) |
| `experiments.py` | 특징 세트 비교, 하이퍼파라미터 튜닝, 자동 특징 선택 |
| `figures/` | 튜닝·비교 그래프 |
| `results/` | 실험 결과 CSV |
| `training.csv`, `testing.csv` | 과제 데이터 (2021년 / 2022년) |

---

## 1. 모델: 확률을 구하는 방법

입력 특징 벡터 **x** = (x₁, …, x_d), 클래스 y ∈ {0, 1}에 대해 베이즈 정리를 쓰면

$$P(y \mid \mathbf{x}) = \frac{P(y)\,P(\mathbf{x}\mid y)}{P(\mathbf{x})} \;\propto\; P(y)\prod_{i=1}^{d} P(x_i \mid y)$$

마지막 식은 **나이브 가정**(클래스가 주어지면 특징끼리 조건부 독립)에서 나온다. 분모 P(**x**)는 두 클래스에 공통이라 비교할 때 지워진다.

### (1) 사전확률 P(y) — 학습 데이터의 상대도수 (MLE)

$$P(y=c) = \frac{N_c}{N}$$

학습 데이터: N = 365, N₁ = 40 → P(y=1) = 0.110, P(y=0) = 0.890

### (2) 우도 P(xᵢ | y) — 클래스별 가우시안

특징이 연속값이므로 클래스 c, 특징 i마다 정규분포를 가정하고 평균·분산을 최대우도로 추정한다.

$$\mu_{c,i} = \frac{1}{N_c}\sum_{n:\,y_n=c} x_{n,i}, \qquad
\sigma^2_{c,i} = \frac{1}{N_c}\sum_{n:\,y_n=c} (x_{n,i}-\mu_{c,i})^2 + \varepsilon$$

$$P(x_i \mid y=c) = \frac{1}{\sqrt{2\pi\sigma^2_{c,i}}}\exp\!\left(-\frac{(x_i-\mu_{c,i})^2}{2\sigma^2_{c,i}}\right)$$

ε는 분산이 0이 되거나 너무 작아지는 것을 막는 **분산 스무딩** 항이다: ε = `var_smoothing` × (전체 데이터에서 가장 큰 특징 분산).

최종 모델이 학습한 파라미터 (σ²는 ε = 0.01 × 224.4 = 2.24를 더한 값):

| | P(y) | μ(temp_range) | σ²(temp_range) | μ(discomfort) | σ²(discomfort) |
|---|---|---|---|---|---|
| y = 0 (정상) | 0.890 | 8.51 | 11.53 | 61.49 | 195.67 |
| y = 1 (이상치) | 0.110 | 8.22 | 4.78 | 84.47 | 8.15 |

### (3) 판정 — 로그 사후확률 비교

확률을 여러 개 곱하면 언더플로가 날 수 있으므로 로그를 취한다.

$$s(\mathbf{x}) = \log P(y{=}1\mid\mathbf{x}) - \log P(y{=}0\mid\mathbf{x})
= \log\frac{P(y{=}1)}{P(y{=}0)} + \sum_i \Big[\log P(x_i\mid 1) - \log P(x_i\mid 0)\Big]$$

$$\hat y = \begin{cases}1 & s(\mathbf{x}) > t\\ 0 & \text{otherwise}\end{cases}$$

t = 0이면 MAP(사후확률이 큰 쪽) 판정이다. t를 바꾸면 사전확률 비율을 e^{-t}배로 조정하는 것과 같다.

코드: `training()`이 `priors`, `means`, `variances`를 dict로 반환하고, `predict()`가 `score()`로 s(**x**)를 계산해서 정수 0 또는 1을 반환한다.

---

## 2. Feature engineering

### 데이터 관찰 (학습 데이터)

- 이상치 40개는 **모두 6~9월**에 있다 (전체의 11%).
- 클래스 간 평균 차이가 가장 큰 특징은 **기온**이다 (평균 기온 12.1 vs 27.9).
- 그런데 **여름만 보면** 최고기온 29~31℃ 구간에서 정상과 이상치가 섞여 있다. 같은 기온일 때 **습도가 높으면 이상치**, 습도가 낮으면 정상인 경우가 많다. 이상치는 "덥고 습한 날"(폭염·열대야)에 가깝다.
- 전력(power)은 이상치 쪽 평균이 높지만(206 vs 292) 겹치는 구간이 넓다.

### 비교한 특징 세트

| 세트 | 구성 | 선택 이유 |
|---|---|---|
| A | 평균/최고/최저 기온 | 클래스 간 차이가 가장 큰 단일 신호 |
| B | A + power | 에너지 도메인: 이상 상황에서 전력 사용량이 증가 |
| C | 원시 특징 7개 전체 | 기준선(baseline) |
| D | 최고기온, power, 계절(season), 일교차 | 이상치가 여름에 몰려 있다는 관찰을 반영한 파생 특징 |
| E | **불쾌지수(discomfort index)** | 기온과 습도를 함께 반영. 도메인 지식(체감 더위)으로 만든 파생 특징 |

파생 특징 정의:
- `temp_range` = 최고기온 − 최저기온 (일교차)
- `season` = −cos(2π(day_of_year − 15)/365) (1월 중순 −1, 7월 중순 +1)
- `discomfort` = 0.81·T + 0.01·RH·(0.99·T − 14.3) + 46.3 (Thom의 불쾌지수, T = 최고기온, RH = 평균습도)

### 결과 (threshold = 0, CV = 학습 데이터 5×5-fold)

| 세트 | CV F1 | Test Acc | Test Prec | Test Rec | Test F1 |
|---|---|---|---|---|---|
| A 기온 | 0.708 | 0.918 | 0.613 | 0.979 | 0.754 |
| B 기온+전력 | 0.729 | 0.923 | 0.630 | 0.979 | 0.767 |
| C 전체 | 0.726 | 0.937 | 0.700 | 0.894 | 0.785 |
| D 파생 | 0.739 | 0.945 | 0.755 | 0.851 | 0.800 |
| E 불쾌지수 | **0.857** | **0.978** | **0.915** | **0.915** | **0.915** |

![feature sets](figures/feature_sets.png)

**해석**
- 기온만 쓰면(A) 여름날을 거의 다 이상치로 잡아서 재현율은 높지만 정밀도가 낮다.
- C처럼 특징을 늘려도 별로 나아지지 않는다. 평균/최고/최저 기온은 서로 강하게 상관되어 있는데(r > 0.95), 나이브 베이즈는 이들을 독립으로 취급하므로 **같은 증거를 세 번 세는 셈**이 되고 확률이 과신된다.
- 기온과 습도의 **상호작용**을 하나의 특징(불쾌지수)으로 미리 묶어 주면 크게 좋아진다(E). 나이브 베이즈는 특징 간 상호작용을 스스로 학습하지 못하므로, 도메인 지식으로 만든 파생 특징이 특히 효과적이다.

---

## 3. Parameter Tuning

하이퍼파라미터:

| 하이퍼파라미터 | 의미 | 탐색 범위 | 선택값 |
|---|---|---|---|
| 판정 임계값 t | s(**x**) > t 이면 1 | −10 ~ 10 (0.5 간격) | **0.0** |
| 분산 스무딩 ε | σ² + ε·max Var | 10⁻⁹ ~ 10⁰ | **10⁻²** |
| 특징 집합 | 4절 참고 | 1023개 부분집합 | **temp_range, discomfort** |

모든 값은 **학습 데이터의 5×5-fold 층화 교차검증 F1**으로 골랐다. 클래스 불균형(11%) 때문에 정확도 대신 F1을 기준으로 삼았다. 테스트 데이터는 선택에 쓰지 않았고, 아래 test 그래프는 참고용이다.

### 판정 임계값 t

![threshold cv](figures/threshold_cv.png)
![threshold test](figures/threshold_test.png)

- t를 낮추면 이상치를 더 쉽게 판정하므로 재현율은 오르고 정밀도는 떨어진다. t를 높이면 그 반대다.
- CV F1은 t = 0(MAP 판정)에서 최대(0.884)였다. 학습 데이터의 사전확률이 이미 실제 비율을 잘 반영하고 있다는 뜻이다.
- 특징 세트별 비교: 기온 위주 세트(A~D)는 t를 +2.5~+3.5로 올려야 CV F1이 최대가 된다(A 0.708→0.791, B 0.729→0.802, C 0.726→0.783, D 0.739→0.828). 상관된 기온 특징 때문에 확률이 과신되는 것을 임계값이 보정하는 것이다. 단일 특징 세트 E는 t = 0이 최적이다.

![threshold by set](figures/threshold_by_set.png)

### 분산 스무딩 ε

![var smoothing cv](figures/var_smoothing_cv.png)
![var smoothing test](figures/var_smoothing_test.png)

- ε ≤ 10⁻³에서는 결과가 거의 같다.
- ε = 10⁻²에서는 분산이 아주 작은 이상치 클래스(σ²(discomfort) = 8.1)의 가우시안이 약간 넓어져서 재현율이 오르고, CV F1이 0.889로 최대가 된다.
- ε ≥ 10⁻¹에서는 분산이 지나치게 커져 두 클래스의 분포 차이가 사라지고, 결국 이상치를 하나도 예측하지 못한다.

---

## 4. 자동 특징 선택 (추가 점수)

손으로 특징을 고르는 대신, 학습 데이터만으로 특징 집합을 **자동으로** 고르는 두 가지 방법을 구현했다 (`experiments.py`).

1. **전수 탐색 (exhaustive search)**: 후보 특징 10개(원시 7개 + 파생 3개)의 모든 부분집합 2¹⁰ − 1 = 1023개에 대해 5×5-fold 층화 CV F1을 계산하고 최고를 고른다. 동점이면 특징 수가 적은 쪽을 고른다.
2. **전진 선택 (greedy forward selection)**: 빈 집합에서 시작해서, CV F1을 가장 많이 올리는 특징을 하나씩 추가한다. 더 이상 오르지 않으면 멈춘다. 특징이 많을 때도 쓸 수 있는 O(d²) 방법이다.

| 순위 | 특징 집합 | CV F1 |
|---|---|---|
| 1 | temp_range, discomfort | 0.884 |
| 2 | max_hum, temp_range, discomfort | 0.865 |
| 3 | discomfort | 0.857 |
| 4 | avg_hum, temp_range, discomfort | 0.844 |
| 5 | max_temp, min_hum, power, temp_range, discomfort | 0.841 |

전진 선택도 `discomfort` (0.857) → `+temp_range` (0.884) 순서로 같은 답에 도달했다.

![forward](figures/forward_selection.png)
![subset size](figures/subset_size.png)

특징 수가 2개를 넘으면 최고 CV F1이 오히려 떨어진다. 나이브 베이즈에서는 상관된 특징을 더할수록 독립 가정이 더 많이 깨지기 때문이다.

> **참고 / 한계:** 테스트 데이터에서는 `discomfort` 하나만 쓴 모델(F1 0.915)이 최종 모델(F1 0.867)보다 좋았다. 이상치가 40개뿐이라 CV 추정의 분산이 크기 때문이다. 하지만 테스트 결과를 보고 모델을 바꾸면 데이터 누수가 되므로, 최종 모델은 CV 절차가 고른 그대로 두었다.

---

## 5. 최종 모델 요약

- 특징: `temp_range`, `discomfort`
- t = 0, ε = 10⁻²
- 5×5-fold CV: acc 0.975 / prec 0.860 / rec 0.920 / F1 0.889
- **Test: acc 0.967 / prec 0.907 / rec 0.830 / F1 0.867**

## 6. 역할 분담

| 팀원 | 담당 |
|---|---|
| `<팀원 A>` | 모델 구현(`training`, `predict`), 확률 계산 설명(1절), 하이퍼파라미터 튜닝 |
| `<팀원 B>` | 데이터 분석, 특징 세트 설계(2절), 자동 특징 선택(4절) |
| 공동 | 실험 그래프, README 작성 |
