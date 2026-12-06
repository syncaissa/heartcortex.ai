//! Native protocol adapters.
//!
//! Each adapter takes a `native` object whose arguments are already validated
//! and rendered. Errors starting with `timeout` map to `native-timeout`.
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

pub fn run(native: &Value) -> Result<Value, String> {
    let timeout = Duration::from_millis(native["timeoutMs"].as_u64().unwrap_or(2000));
    match native["protocol"].as_str().unwrap_or("") {
        "modbus-tcp" => modbus(native, timeout),
        "process" => process(native, timeout),
        other => Err(format!("no adapter for protocol {other}")),
    }
}

/// Modbus TCP: functions 3 (read holding registers) and 6 (write one).
fn modbus(native: &Value, timeout: Duration) -> Result<Value, String> {
    let target = native["target"].as_str().unwrap_or("");
    // target: tcp:<host>:<port>:<unit>
    let rest = target.strip_prefix("tcp:").ok_or("modbus target must be tcp:<host>:<port>:<unit>")?;
    let (address, unit) = rest.rsplit_once(':').ok_or("modbus target has no unit")?;
    let unit: u8 = unit.parse().map_err(|_| "bad modbus unit")?;
    let request = &native["request"];
    let function = request["function"].as_u64().ok_or("no function")? as u8;
    // Modbus addresses in documents count from 40001.
    let register = request["register"].as_u64().ok_or("no register")?;
    let register = register.checked_sub(40_001).unwrap_or(register) as u16;
    let (word, read) = match function {
        3 => (request["count"].as_u64().unwrap_or(1) as u16, true),
        6 => (request["value"].as_u64().ok_or("no value")? as u16, false),
        _ => return Err(format!("modbus function {function} not supported")),
    };
    let addr = address.to_socket_addrs().map_err(|e| e.to_string())?.next().ok_or("no address")?;
    let mut stream = TcpStream::connect_timeout(&addr, timeout).map_err(net_error)?;
    stream.set_read_timeout(Some(timeout)).map_err(net_error)?;
    stream.set_write_timeout(Some(timeout)).map_err(net_error)?;
    let mut frame = vec![0, 1, 0, 0, 0, 6, unit, function];
    frame.extend(register.to_be_bytes());
    frame.extend(word.to_be_bytes());
    stream.write_all(&frame).map_err(net_error)?;
    let mut head = [0u8; 8];
    stream.read_exact(&mut head).map_err(net_error)?;
    if head[7] & 0x80 != 0 {
        let mut code = [0u8; 1];
        stream.read_exact(&mut code).map_err(net_error)?;
        return Err(format!("modbus exception {}", code[0]));
    }
    let length = u16::from_be_bytes([head[4], head[5]]) as usize;
    if !(2..=260).contains(&length) {
        return Err("bad modbus length".to_string());
    }
    let mut body = vec![0u8; length - 2];
    stream.read_exact(&mut body).map_err(net_error)?;
    if read {
        let registers: Vec<u16> =
            body.get(1..).unwrap_or(&[]).chunks_exact(2).map(|c| u16::from_be_bytes([c[0], c[1]])).collect();
        Ok(json!({"registers": registers}))
    } else {
        Ok(json!({"written": word}))
    }
}

fn net_error(e: std::io::Error) -> String {
    match e.kind() {
        std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock => format!("timeout: {e}"),
        _ => e.to_string(),
    }
}

/// Runs a program from an argument list. There is never a shell.
fn process(native: &Value, timeout: Duration) -> Result<Value, String> {
    let argv: Vec<String> = native["request"]["argv"]
        .as_array()
        .ok_or("no argv")?
        .iter()
        .map(|a| a.as_str().map_or_else(|| a.to_string(), str::to_string))
        .collect();
    let (program, args) = argv.split_first().ok_or("empty argv")?;
    let mut child = Command::new(program)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| e.to_string())?;
    let started = Instant::now();
    loop {
        if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
            let mut out = String::new();
            if let Some(mut stdout) = child.stdout.take() {
                let _ = stdout.by_ref().take(65_536).read_to_string(&mut out);
            }
            return if status.success() { Ok(json!({"stdout": out})) } else { Err(format!("exit status {status}")) };
        }
        if started.elapsed() > timeout {
            let _ = child.kill();
            let _ = child.wait();
            return Err("timeout: process killed".to_string());
        }
        std::thread::sleep(Duration::from_millis(10));
    }
}
