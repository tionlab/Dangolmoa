//! baseline: 날마다 "앞뒤 window 일 안의 같은 요일 유형 날들" 의 평균 방문 인구 (기준선, '평소').
//! d2 방문객 예측의 _history 안쪽 이중 반복문과 같은 규칙. 합은 날짜 순서대로 더한다.
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Deserialize)]
struct Req {
    dates: Vec<i64>,         // 1970-01-01 부터 지난 날 수
    daytype: Vec<i64>,       // 요일 유형 번호 (같은 번호끼리 묶음)
    visit: Vec<Option<f64>>, // 그날 방문 인구 (없으면 null)
    window: i64,
}

pub fn run(v: Value) -> Result<Value, String> {
    let r: Req = serde_json::from_value(v).map_err(|e| e.to_string())?;
    let n = r.dates.len();
    if r.daytype.len() != n || r.visit.len() != n {
        return Err("배열 길이가 다릅니다".into());
    }
    let mut out: Vec<Option<f64>> = Vec::with_capacity(n);
    for i in 0..n {
        let (mut rows, mut cnt, mut sum) = (0usize, 0usize, 0.0f64);
        for j in 0..n {
            if j == i || r.daytype[j] != r.daytype[i] || (r.dates[j] - r.dates[i]).abs() > r.window {
                continue;
            }
            rows += 1;
            if let Some(x) = r.visit[j] {
                if !x.is_nan() {
                    sum += x;
                    cnt += 1;
                }
            }
        }
        out.push(if rows >= 2 && cnt > 0 { Some(sum / cnt as f64) } else { None });
    }
    Ok(json!({ "baseline": out }))
}
