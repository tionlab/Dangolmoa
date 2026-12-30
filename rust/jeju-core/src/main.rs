//! jeju-core: 제주 상점 에이전트의 속도가 필요한 계산만 맡는 실행 파일 (std + serde_json 만 사용).
//!   jeju-core <명령>   stdin 으로 JSON 요청 한 개 → stdout 으로 JSON 결과 한 개
//!   jeju-core serve    상주 모드: 한 줄에 {"cmd": "...", ...요청} → 한 줄에 {"ok": true, "result": ...} 또는 {"ok": false, "error": "..."}
//! 명령: baseline · similar-days · ping
mod baseline;
mod similar;

use serde_json::{json, Value};
use std::io::{BufRead, Read, Write};

fn dispatch(cmd: &str, req: Value) -> Result<Value, String> {
    match cmd {
        "baseline" => baseline::run(req),
        "similar-days" => similar::run(req),
        "ping" => Ok(json!({ "pong": true, "version": env!("CARGO_PKG_VERSION") })),
        _ => Err(format!("모르는 명령: {cmd}")),
    }
}

fn serve() {
    let (stdin, stdout) = (std::io::stdin(), std::io::stdout());
    let mut out = stdout.lock();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let res = serde_json::from_str::<Value>(&line).map_err(|e| e.to_string()).and_then(|mut v| {
            let cmd = v.get("cmd").and_then(Value::as_str).unwrap_or("").to_string();
            if let Some(o) = v.as_object_mut() {
                o.remove("cmd");
            }
            dispatch(&cmd, v)
        });
        let reply = match res {
            Ok(r) => json!({ "ok": true, "result": r }),
            Err(e) => json!({ "ok": false, "error": e }),
        };
        if writeln!(out, "{reply}").and_then(|_| out.flush()).is_err() {
            break;
        }
    }
}

fn main() {
    let cmd = std::env::args().nth(1).unwrap_or_default();
    if cmd == "serve" {
        return serve();
    }
    let mut body = String::new();
    if cmd != "ping" && std::io::stdin().read_to_string(&mut body).is_err() {
        eprintln!("stdin 을 읽지 못했습니다");
        std::process::exit(2);
    }
    let req = if body.trim().is_empty() { json!({}) } else { serde_json::from_str(&body).unwrap_or(Value::Null) };
    match dispatch(&cmd, req) {
        Ok(r) => println!("{r}"),
        Err(e) => {
            eprintln!("{e}");
            std::process::exit(1);
        }
    }
}
