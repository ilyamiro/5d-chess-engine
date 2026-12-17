//! Middle-game positions for the missing-piece games: odds_mid <games.tsv> <max eval> <seed>
//! Each line of the file is `id<TAB>position<TAB>moves<TAB>evals of the actions after the opening`.
//! For each game and number of active timelines (1, 2, 3 or more) it draws one position after action
//! 8 where the side to move isn't in check, the engine's own score is within <max eval> of even, and
//! one board this side must play on has a rook, a knight and a bishop of it. From that board it takes
//! one piece of each kind away, only there ("now") or also from the earlier boards of the timeline
//! ("past"). Prints one JSON line per position, with what each piece can do before it's taken away.
use kairos::core::action::{ExtMove, FullMove};
use kairos::core::bitboard::{marked_pos, pmask};
use kairos::core::board::Board;
use kairos::core::multiverse::MoveList;
use kairos::core::piece::*;
use kairos::core::state::State;
use kairos::core::variants::position_from_uci;
use kairos::core::vec4::Vec4;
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

/// What the piece on `p` can do now: moves on its board and to other boards, captures, and the moves
/// after which it would itself attack a king, or two pieces that aren't pawns.
fn abilities(s: &State, p: Vec4) -> String {
    let c = s.player();
    let mut ml = MoveList::new();
    s.multiverse().gen_moves(p, c, &mut ml);
    let mut n = [0usize; 10];
    for &(q0, bb) in &ml {
        let here = q0.tl() == p.tl();
        for d in marked_pos(bb) {
            let to = Vec4::from_xy(d, q0);
            n[!here as usize] += 1;
            if s.board(q0.l(), q0.t(), c).hostile(c) & pmask(d) != 0 {
                n[2 + !here as usize] += 1;
            }
            let mut s2 = s.clone();
            let fm = FullMove::new(p, to);
            if !s2.apply_move::<false>(fm) {
                continue;
            }
            let np = fm.new_position(s);
            let (l, (t, e)) = (np.l(), s2.get_timeline_end(np.l()));
            let mut m = s2.multiverse().clone();
            let b = *m.board(l, t, e);
            let safe = !b.is_under_attack(d, c);
            m.append_board(l, b);
            let from = Vec4::from_xy(d, Vec4::new(0, 0, if e { t + 1 } else { t }, l));
            let mut m2 = MoveList::new();
            m.gen_moves(from, c, &mut m2);
            let (mut king, mut king_far, mut big) = (false, false, 0);
            for &(r, hits) in &m2 {
                let b = m.board(r.l(), r.t(), c);
                let k = hits & b.hostile(c) & b.royal();
                king |= k != 0;
                king_far |= k != 0 && r.tl() != from.tl();
                big += (hits & b.hostile(c) & !b.lpawn()).count_ones();
            }
            n[4] += king as usize;
            n[5] += king_far as usize;
            n[6] += (king && safe) as usize;
            n[7] += (big >= 2) as usize;
            n[8] += (big >= 2 && safe) as usize;
            n[9] += safe as usize;
        }
    }
    let names = ["here", "away", "take_here", "take_away", "check", "check_away", "check_safe", "fork", "fork_safe", "safe"];
    names.iter().zip(n).map(|(k, v)| format!("\"{k}\":{v}")).collect::<Vec<_>>().join(",")
}

fn sound(pos: &str) -> Option<State> {
    let s = position_from_uci(pos).ok()?;
    (!s.royal_capturable(s.player())).then_some(s)
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let (near, mut st): (i32, u64) = (a[2].parse().unwrap(), a[3].parse().unwrap());
    let mut rnd = move |n: usize| {
        // splitmix64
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
        let mut pools: [Vec<(usize, State, Vec<i32>)>; 3] = Default::default();
        // Some games come from older engines, whose rules differed in details: those end here.
        'game: for (k, action) in actions.iter().enumerate() {
            let c = s.player();
            if k >= 8 && k >= skip && evals[k - skip].abs() <= near && !s.has_phantom_check() {
                let lines: Vec<i32> = s
                    .mandatory_lines()
                    .filter(|&l| {
                        let (t, e) = s.get_timeline_end(l);
                        let b = s.board(l, t, e);
                        let me = b.friendly(c);
                        [b.rook(), b.knight(), b.bishop()].iter().all(|x| x & me != 0)
                    })
                    .collect();
                if !lines.is_empty() {
                    pools[s.active_timelines().min(3) - 1].push((k, s.clone(), lines));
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
            let (k, s, lines) = &pool[rnd(pool.len())];
            let l = lines[rnd(lines.len())];
            let (t, c) = s.get_timeline_end(l);
            let b = s.board(l, t, c);
            let base = text(&s.multiverse().get_boards(true));
            let back = position_from_uci(&base).expect("own position");
            assert_eq!((back.hash(), back.get_present()), (s.hash(), s.get_present()), "{}", f[0]);
            let mut out = Vec::new();
            let mut whole = true;
            for (kind, bb) in [("R", b.rook()), ("N", b.knight()), ("B", b.bishop()), ("Q", b.queen()), ("P", b.pawn())] {
                let own: Vec<i32> = marked_pos(bb & b.friendly(c)).collect();
                if own.is_empty() {
                    continue;
                }
                let sq = own[rnd(own.len())];
                let (now, past) = (without(s, l, sq, false), without(s, l, sq, true));
                let (sn, sp) = (sound(&now), sound(&past));
                let (Some(sn), Some(sp)) = (sn, sp) else {
                    count(&format!("{kind} opens a king capture"));
                    whole &= !"RNB".contains(kind);
                    continue;
                };
                out.push(format!(
                    "\"{kind}\":{{\"sq\":\"{}{}\",\"check_now\":{},\"check_past\":{},{},\"now\":\"{now}\",\"past\":\"{past}\"}}",
                    (b'a' + (sq & 7) as u8) as char,
                    (sq >> 3) + 1,
                    sn.has_phantom_check(),
                    sp.has_phantom_check(),
                    abilities(s, Vec4::from_xy(sq, Vec4::new(0, 0, t, l)))
                ));
            }
            if !whole {
                continue;
            }
            count("kept");
            let (lo, hi) = s.get_lines_range();
            println!(
                "{{\"id\":\"{}\",\"action\":{k},\"of\":{},\"active\":{},\"lines\":{},\"line\":{l},\"turn\":{t},\"black\":{c},\"eval\":{},\"base\":\"{base}\",{}}}",
                f[0],
                actions.len(),
                s.active_timelines(),
                hi - lo + 1,
                evals[k - skip],
                out.join(",")
            );
        }
    }
    let mut t: Vec<_> = tally.into_iter().collect();
    t.sort();
    eprintln!("{t:?}");
}
