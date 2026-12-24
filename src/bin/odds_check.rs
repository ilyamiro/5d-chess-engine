//! Checks opening files ("G <promo> <position> moves ..."): every action must be legal, also with
//! respect to check, and the game must still be open. Prints the lines that pass; counts to stderr.
//! odds_check <file.g>
//! odds_check random <n> <seed> [board]: n different random openings of 4 actions from Turn Zero
//! (both starting boards `board`, the normal one by default), each action drawn uniformly from the
//! legal moves that stay on their own board.
use kairos::core::action::ExtMove;
use kairos::core::hypercuboid::HcInfo;
use kairos::core::promotion::PromotionOptions;
use kairos::core::state::State;
use kairos::core::variants::position_from_uci;

fn play(pos: &str, moves: &str) -> Result<(), String> {
    let mut s: State = position_from_uci(pos)?;
    s.set_promotion_options(PromotionOptions(1));
    for action in moves.split("submit").map(str::trim).filter(|a| !a.is_empty()) {
        let player = s.get_present().1;
        for tok in action.split_whitespace() {
            let mv = ExtMove::parse(tok)?;
            let p = mv.fm.from;
            if s.get_board_ptr(p.l(), p.t(), player).is_none() || s.get_timeline_end(p.l()) != (p.t(), player) {
                return Err("not from a playable board".into());
            }
            let n = s.normalize_promotion(mv).ok_or("bad promotion")?;
            if !s.apply_ext::<false>(n) {
                return Err("illegal move".into());
            }
        }
        if !s.submit::<false>() {
            return Err("action does not move the present".into());
        }
        if s.first_check(s.get_present().1).is_some() {
            return Err("king left in check".into());
        }
    }
    let (w, ss) = HcInfo::build_hc(&s);
    if w.search(&s, ss).next().is_none() {
        return Err("game already over".into());
    }
    Ok(())
}

const STD: &str = "r*nbqk*bnr*/p*p*p*p*p*p*p*p*/8/8/8/8/P*P*P*P*P*P*P*P*/R*NBQK*BNR*";

fn random(n: usize, mut st: u64, board: &str) {
    let pos = format!("size 8x8 odd fen [{board}:0:0:b][{board}:0:1:w]");
    let mut rnd = move || {
        // splitmix64
        st = st.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = st;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    };
    let sq = |i: u64| format!("{}{}", (b'a' + (i % 8) as u8) as char, i / 8 + 1);
    let mut seen = std::collections::HashSet::new();
    while seen.len() < n {
        let mut moves = String::new();
        for t in ["(0T1)", "(0T1)", "(0T2)", "(0T2)"] {
            loop {
                let r = rnd() >> 20;
                let next = format!("{moves}{t}{}{} submit ", sq(r % 64), sq(r / 64 % 64));
                if play(&pos, &next).is_ok() {
                    moves = next;
                    break;
                }
            }
        }
        if seen.insert(moves.clone()) {
            println!("G 1 {pos} moves {}", moves.trim());
        }
    }
}

fn main() {
    let path = std::env::args().nth(1).expect("odds_check <file.g>");
    if path == "random" {
        let a: Vec<u64> = std::env::args().skip(2).take(2).map(|x| x.parse().expect("number")).collect();
        return random(a[0] as usize, a[1], &std::env::args().nth(4).unwrap_or(STD.into()));
    }
    let (mut ok, mut bad) = (0, std::collections::BTreeMap::<String, usize>::new());
    for line in std::fs::read_to_string(&path).expect("read").lines() {
        let Some((pos, moves)) = line.strip_prefix("G 1 ").and_then(|r| r.split_once(" moves ")) else { continue };
        match play(pos, moves) {
            Ok(()) => {
                ok += 1;
                println!("{line}");
            }
            Err(e) => *bad.entry(e).or_default() += 1,
        }
    }
    eprintln!("{path}: {ok} ok, rejected {bad:?}");
}
