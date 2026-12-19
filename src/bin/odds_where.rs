//! Positions for the piece-value analysis (run W): odds_where <games.tsv> <max eval> <seed>
//! For each game and number of active timelines (1, 2, 3 or more) it draws one position after action 8
//! where the side to move isn't in check and the engine's own score is within <max eval> of even.
//! With one timeline the board it must play on needs two rooks, knights or bishops of the side to move;
//! with more, the side also needs one on a board of an active timeline where it may move or where the
//! opponent moves next. From each kind of board ("must", "may", "wait") one rook, knight or bishop is
//! taken away from the last board only, as in a capture: the board at random among those of that kind,
//! the kind at random among those on it, the square at random. With one timeline two pieces are taken
//! from the "must" board, in two separate cells. Prints one JSON line per position.
use kairos::core::action::ExtMove;
use kairos::core::bitboard::marked_pos;
use kairos::core::board::Board;
use kairos::core::piece::*;
use kairos::core::state::State;
use kairos::core::variants::position_from_uci;
use std::collections::HashMap;

type Spec = (i32, i32, bool, String);

fn text(boards: &[Spec]) -> String {
    let b: Vec<String> = boards.iter().map(|(l, t, c, f)| format!("[{f}:{l}:{t}:{}]", if *c { "b" } else { "w" })).collect();
    format!("size 8x8 odd fen {}", b.concat())
}

/// The boards of `l` without the piece on `sq` of its last board; with `past`, it's followed back.
fn without(s: &State, l: i32, sq: i32, past: bool) -> String {
    let mut boards = s.multiverse().get_boards(true);
    let mut rows: Vec<usize> = (0..boards.len()).filter(|&i| boards[i].0 == l).collect();
    rows.sort_by_key(|&i| (boards[i].1, boards[i].2));
    let at = |i: usize| -> &Board { s.board(boards[i].0, boards[i].1, boards[i].2) };
    let (mut sq, mut out) = (sq, Vec::new());
    let name = |b: &Board, q: i32| piece_name(b.get_piece(q));
    let kind = name(at(*rows.last().unwrap()), sq);
    for (k, &i) in rows.iter().enumerate().rev() {
        let b = at(i);
        let mut nb = *b;
        nb.clear_square(sq);
        out.push((i, nb.get_fen(true)));
        if !past || k == 0 {
            break;
        }
        // Where it stood one board earlier: the same square, or the one its kind left since.
        let p = at(rows[k - 1]);
        if name(p, sq) != kind {
            let left: Vec<i32> = (0..64).filter(|&q| name(p, q) == kind && name(b, q) != kind).collect();
            if left.len() != 1 {
                break; // it came from another board
            }
            sq = left[0];
        }
    }
    for (i, f) in out {
        boards[i].3 = f;
    }
    text(&boards)
}

fn sound(pos: &str) -> Option<State> {
    let s = position_from_uci(pos).ok()?;
    (!s.royal_capturable(s.player())).then_some(s)
}

fn own(s: &State, l: i32) -> Vec<(char, i32)> {
    let c = s.player();
    let (t, e) = s.get_timeline_end(l);
    let b = s.board(l, t, e);
    let mut v = Vec::new();
    for (k, bb) in [('R', b.rook()), ('N', b.knight()), ('B', b.bishop())] {
        v.extend(marked_pos(bb & b.friendly(c) & !b.queen()).map(|q| (k, q)));
    }
    v
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let (near, mut st): (i32, u64) = (a[2].parse().unwrap(), a[3].parse().unwrap());
    let mut rnd = move |n: usize| {
        st = st.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = st;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        ((z ^ (z >> 31)) % n as u64) as usize
    };
    let mut tally: HashMap<String, usize> = HashMap::new();
    for line in std::fs::read_to_string(&a[1]).expect("read").lines() {
        let f: Vec<&str> = line.split('\t').collect();
        let evals: Vec<i32> = f[3].split(',').map(|x| x.parse().unwrap_or(99999)).collect();
        let mut s = position_from_uci(f[1]).expect("position");
        let actions: Vec<&str> = f[2].split("submit").map(str::trim).filter(|x| !x.is_empty()).collect();
        let skip = actions.len() - evals.len();
        let mut pools: [Vec<(usize, State, Vec<(&'static str, Vec<i32>)>)>; 3] = Default::default();
        'game: for (k, action) in actions.iter().enumerate() {
            if k >= 8 && k >= skip && evals[k - skip].abs() <= near && !s.has_phantom_check() {
                let stt = s.get_timeline_status();
                let (amin, amax) = s.get_active_range();
                let g = s.active_timelines().min(3);
                let keep = |v: &Vec<i32>, need: usize| -> Vec<i32> {
                    v.iter().copied().filter(|&l| amin <= l && l <= amax && own(&s, l).len() >= need).collect()
                };
                let must = keep(&stt.mandatory, if g == 1 { 2 } else { 1 });
                let kinds: Vec<(&'static str, Vec<i32>)> = if g == 1 {
                    vec![("must", must)]
                } else {
                    vec![("must", must), ("may", keep(&stt.optional, 1)), ("wait", keep(&stt.unplayable, 1))]
                };
                let ok = !kinds[0].1.is_empty() && (g == 1 || kinds[1..].iter().any(|(_, v)| !v.is_empty()));
                if ok {
                    pools[g - 1].push((k, s.clone(), kinds.into_iter().filter(|(_, v)| !v.is_empty()).collect()));
                }
            }
            for tok in action.split_whitespace() {
                let mv = s.normalize_promotion(ExtMove::parse(tok).expect("move"));
                if !mv.is_some_and(|m| s.apply_ext::<false>(m)) {
                    *tally.entry("games with a move these rules don't allow".into()).or_default() += 1;
                    pools = Default::default();
                    break 'game;
                }
            }
            if !s.submit::<false>() {
                *tally.entry("games with a turn these rules don't allow".into()).or_default() += 1;
                pools = Default::default();
                break 'game;
            }
        }
        for (g, pool) in pools.iter().enumerate() {
            if pool.is_empty() {
                continue;
            }
            let mut count = |x: &str| *tally.entry(format!("{} {x}", g + 1)).or_default() += 1;
            count("drawn");
            let (k, s, kinds) = &pool[rnd(pool.len())];
            let base = text(&s.multiverse().get_boards(true));
            let back = position_from_uci(&base).expect("own position");
            assert_eq!((back.hash(), back.get_present()), (s.hash(), s.get_present()), "{}", f[0]);
            let mut cells = Vec::new();
            for (kind, lines) in kinds {
                let l = lines[rnd(lines.len())];
                let mut pieces = own(s, l);
                for _ in 0..if g == 0 { 2 } else { 1 } {
                    // kind at random among those on the board, then the square at random
                    let mut ks: Vec<char> = pieces.iter().map(|p| p.0).collect();
                    ks.dedup();
                    if ks.is_empty() {
                        break;
                    }
                    let kc = ks[rnd(ks.len())];
                    let of: Vec<usize> = (0..pieces.len()).filter(|&i| pieces[i].0 == kc).collect();
                    let (pk, sq) = pieces.remove(of[rnd(of.len())]);
                    let fen = without(s, l, sq, false);
                    match sound(&fen) {
                        None => count(&format!("{kind} {pk} opens a king capture")),
                        Some(sn) => cells.push(format!(
                            "{{\"board\":\"{kind}\",\"kind\":\"{pk}\",\"line\":{l},\"sq\":\"{}{}\",\"check\":{},\"fen\":\"{fen}\"}}",
                            (b'a' + (sq & 7) as u8) as char,
                            (sq >> 3) + 1,
                            sn.has_phantom_check()
                        )),
                    }
                }
            }
            if cells.is_empty() {
                continue;
            }
            count("kept");
            println!(
                "{{\"id\":\"{}\",\"action\":{k},\"of\":{},\"active\":{},\"black\":{},\"eval\":{},\"base\":\"{base}\",\"cells\":[{}]}}",
                f[0],
                actions.len(),
                s.active_timelines(),
                s.player(),
                evals[k - skip],
                cells.join(",")
            );
        }
    }
    let mut t: Vec<_> = tally.into_iter().collect();
    t.sort();
    eprintln!("{t:?}");
}
