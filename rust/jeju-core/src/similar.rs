//! similar-days: 닮은 날 찾기. 과거 날들 중 같은 요일 묶음 · 공휴일 · 비 조건이 맞는 날의
//! '평소 대비 비율' 사분위(25/50/75%)와 개수를 돌려준다. 닮은 날이 min_similar 보다 적으면 조건을 뒤에서부터 하나씩 푼다.
//! 분위수는 numpy(linear) 와 같은 식. before 가 있으면 그 날짜 이전 기록만 쓴다(백테스트).
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Deserialize)]
struct Hist {
    date: Vec<i64>,
    key7: Vec<i64>,
    holiday: Vec<bool>,
    rainy: Vec<bool>,
    ratio: Vec<f64>,
}

#[derive(Deserialize)]
struct Query {
    key7: i64,
    holiday: bool,
    rain: bool,
    before: Option<i64>,
}

#[derive(Deserialize)]
struct Req {
    hist: Hist,
    queries: Vec<Query>,
    min_similar: usize,
    up: f64,
    down: f64,
}

fn lerp(a: f64, b: f64, t: f64) -> f64 {
    let d = b - a;
    if t >= 0.5 { b - d * (1.0 - t) } else { a + d * t }
}

/// numpy.quantile(method="linear") 와 같은 값. sorted 는 오름차순, 비어 있지 않아야 한다
fn quantile(sorted: &[f64], q: f64) -> f64 {
    let idx = (sorted.len() - 1) as f64 * q;
    let lo = idx.floor();
    let hi = (lo as usize + 1).min(sorted.len() - 1);
    lerp(sorted[lo as usize], sorted[hi], idx - lo)
}

pub fn run(v: Value) -> Result<Value, String> {
    let r: Req = serde_json::from_value(v).map_err(|e| e.to_string())?;
    let h = &r.hist;
    let n = h.date.len();
    if [h.key7.len(), h.holiday.len(), h.rainy.len(), h.ratio.len()].iter().any(|&l| l != n) {
        return Err("배열 길이가 다릅니다".into());
    }
    let mut out = Vec::with_capacity(r.queries.len());
    for q in &r.queries {
        let mut conds: Vec<&str> = vec!["weekday"];
        if q.holiday {
            conds.push("holiday");
        }
        if q.rain {
            conds.push("rainy");
        }
        let mut relaxed: Vec<&str> = Vec::new();
        let sim: Vec<usize> = loop {
            let sim: Vec<usize> = (0..n)
                .filter(|&i| {
                    q.before.map_or(true, |b| h.date[i] < b)
                        && conds.iter().all(|c| match *c {
                            "weekday" => h.key7[i] == q.key7,
                            "holiday" => h.holiday[i],
                            _ => h.rainy[i],
                        })
                })
                .collect();
            if sim.len() >= r.min_similar || conds.len() == 1 {
                break sim;
            }
            relaxed.push(if conds.pop() == Some("holiday") { "공휴일" } else { "비" });
        };
        let mut ratios: Vec<f64> = sim.iter().map(|&i| h.ratio[i]).collect();
        ratios.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let (low, mid, high) = if ratios.is_empty() {
            (1.0, 1.0, 1.0)
        } else {
            (quantile(&ratios, 0.25), quantile(&ratios, 0.5), quantile(&ratios, 0.75))
        };
        let mut dates: Vec<i64> = sim.iter().map(|&i| h.date[i]).collect();
        dates.sort_by(|a, b| b.cmp(a));
        dates.truncate(7);
        out.push(json!({
            "index": mid, "low": low, "high": high, "n": sim.len(),
            "n_more": ratios.iter().filter(|&&x| x > r.up).count(),
            "n_less": ratios.iter().filter(|&&x| x < r.down).count(),
            "relaxed": relaxed, "used": conds, "similar_dates": dates,
        }));
    }
    Ok(json!({ "results": out }))
}
