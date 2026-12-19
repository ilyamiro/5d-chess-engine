//! Positions and descriptions for run Y (why runs M and W disagree with two timelines).
//!   odds_why annotate <tsv: key, position, line>       one JSON description per row
//!   odds_why build <games.tsv> <max eval> <seed> <groups, e.g. 12> <pool name>
//!   odds_why future <games.tsv> <ids>                   active timelines after every action
//! build: for each game and number of active timelines it draws one position after action 8 where the
//! side to move isn't in check, Kairos's own score is within <max eval> of even, and a board it must play
//! on has at least one of its Rooks, Knights or Bishops (no other condition). On one such board, at
//! random, it takes away one Rook, one Knight and one Bishop, each kind that is there, from the last
//! board only ("now"), as run M did. Each position carries the description used to tell M's and W's
//! choices apart.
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


const VAL: [(char, i32); 5] = [('P', 1), ('N', 3), ('B', 3), ('R', 5), ('Q', 9)];

fn counts(b: &Board, c: bool) -> [i32; 5] {
    let m = b.friendly(c);
    let bbs = [b.pawn() | b.brawn(), b.knight(), b.bishop(), b.rook(), b.queen()];
    let mut n = [0; 5];
    for i in 0..5 {
        n[i] = (bbs[i] & m).count_ones() as i32;
    }
    n
}

fn mat(n: &[i32; 5]) -> i32 {
    n.iter().zip(VAL.iter()).map(|(a, (_, v))| a * v).sum()
}

fn hv(t: (i32, bool)) -> i32 {
    2 * t.0 + t.1 as i32
}

/// Description of a position and of the board on line `l` that a piece is taken from.
fn describe(s: &State, l: i32) -> String {
    let c = s.player();
    let stt = s.get_timeline_status();
    let (amin, amax) = s.get_active_range();
    let (lo, hi) = s.get_lines_range();
    let present = hv(s.get_present());
    let act = |v: &Vec<i32>| v.iter().filter(|&&x| amin <= x && x <= amax).count();
    let kind_of = |x: i32| {
        if stt.mandatory.contains(&x) { "must" } else if stt.optional.contains(&x) { "may" } else { "wait" }
    };
    let others: Vec<String> = (amin..=amax).filter(|&x| x != l).map(|x| format!("\"{}\"", kind_of(x))).collect();
    let (te, ce) = s.get_timeline_end(l);
    let b = s.board(l, te, ce);
    let (own, opp) = (counts(b, c), counts(b, !c));
    let (mut own_all, mut opp_all, mut minor_all, mut own_other) = (0, 0, 0, 0);
    for x in amin..=amax {
        let (t, e) = s.get_timeline_end(x);
        let bx = s.board(x, t, e);
        let (o, p) = (counts(bx, c), counts(bx, !c));
        own_all += mat(&o);
        opp_all += mat(&p);
        minor_all += o[1] + o[2] + o[3];
        if x != l {
            own_other += o[1] + o[2] + o[3];
        }
    }
    let start = |x: i32| hv(s.multiverse().get_timeline_start(x));
    let newest = (amin..=amax).filter(|&x| x != 0).map(|x| present - start(x)).min().unwrap_or(-1);
    let offsets: Vec<String> = (amin..=amax).filter(|&x| x != l).map(|x| (hv(s.get_timeline_end(x)) - present).to_string()).collect();
    // White's new timelines are positive in Kairos, Black's negative.
    let (made_w, made_b) = (hi, -lo);
    let (mine, theirs) = if c { (made_b, made_w) } else { (made_w, made_b) };
    let mover_line = l != 0 && ((l > 0) != c);
    format!(
        "{{\"active\":{},\"lines\":{},\"n_must\":{},\"n_may\":{},\"n_wait\":{},\"others\":[{}],\"offsets\":[{}],\
\"own\":{:?},\"opp\":{:?},\"own_mat\":{},\"opp_mat\":{},\"own_all\":{},\"opp_all\":{},\"minor_all\":{},\"own_other\":{},\
\"line\":{l},\"main_line\":{},\"mover_line\":{},\"line_age\":{},\"newest_age\":{},\"made_mine\":{mine},\"made_theirs\":{theirs},\"present\":{present}}}",
        s.active_timelines(),
        hi - lo + 1,
        act(&stt.mandatory),
        act(&stt.optional),
        act(&stt.unplayable),
        others.join(","),
        offsets.join(","),
        own,
        opp,
        mat(&own),
        mat(&opp),
        own_all,
        opp_all,
        minor_all,
        own_other,
        l == 0,
        mover_line,
        present - start(l),
        newest,
    )
}

fn annotate(path: &str) {
    for row in std::fs::read_to_string(path).expect("read").lines() {
        let f: Vec<&str> = row.split('\t').collect();
        let s = position_from_uci(f[1]).expect("position");
        println!("{{\"key\":\"{}\",\"d\":{}}}", f[0], describe(&s, f[2].parse().unwrap()));
    }
}

/// For each game in <games.tsv> whose id is in <ids>, the number of active timelines after every action.
fn future(games: &str, ids: &str) {
    let want: std::collections::HashSet<String> = std::fs::read_to_string(ids).expect("ids").lines().map(String::from).collect();
    for line in std::fs::read_to_string(games).expect("read").lines() {
        let f: Vec<&str> = line.split('\t').collect();
        if !want.contains(f[0]) {
            continue;
        }
        let mut s = position_from_uci(f[1]).expect("position");
        let mut seq = Vec::new();
        'game: for action in f[2].split("submit").map(str::trim).filter(|x| !x.is_empty()) {
            seq.push(s.active_timelines());
            for tok in action.split_whitespace() {
                let mv = s.normalize_promotion(ExtMove::parse(tok).expect("move"));
                if !mv.is_some_and(|m| s.apply_ext::<false>(m)) {
                    break 'game;
                }
            }
            if !s.submit::<false>() {
                break;
            }
        }
        println!("{}\t{}", f[0], seq.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(","));
    }
}

/// Run Y's positions: see the top of this file.
fn build(games: &str, near: i32, mut st: u64, groups: &str, pool: &str) {
    let want: Vec<usize> = groups.chars().map(|c| c.to_digit(10).unwrap() as usize).collect();
    let mut rnd = move |n: usize| {
        st = st.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = st;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        ((z ^ (z >> 31)) % n as u64) as usize
    };
    let mut tally: HashMap<String, usize> = HashMap::new();
    for line in std::fs::read_to_string(games).expect("read").lines() {
        let f: Vec<&str> = line.split('\t').collect();
        let evals: Vec<i32> = f[3].split(',').map(|x| x.parse().unwrap_or(99999)).collect();
        let mut s = position_from_uci(f[1]).expect("position");
        let actions: Vec<&str> = f[2].split("submit").map(str::trim).filter(|x| !x.is_empty()).collect();
        let skip = actions.len() - evals.len();
        let mut pools: [Vec<(usize, State, Vec<i32>)>; 3] = Default::default();
        let mut seq = Vec::new();
        let mut whole = true;
        'game: for (k, action) in actions.iter().enumerate() {
            seq.push(s.active_timelines());
            if k >= 8 && k >= skip && evals[k - skip].abs() <= near && !s.has_phantom_check() {
                let (amin, amax) = s.get_active_range();
                let must: Vec<i32> =
                    s.get_timeline_status().mandatory.into_iter().filter(|&l| amin <= l && l <= amax && !own(&s, l).is_empty()).collect();
                if !must.is_empty() {
                    pools[s.active_timelines().min(3) - 1].push((k, s.clone(), must));
                }
            }
            for tok in action.split_whitespace() {
                let mv = s.normalize_promotion(ExtMove::parse(tok).expect("move"));
                if !mv.is_some_and(|m| s.apply_ext::<false>(m)) {
                    *tally.entry("games with a move these rules don't allow".into()).or_default() += 1;
                    whole = false;
                    break 'game;
                }
            }
            if !s.submit::<false>() {
                *tally.entry("games with a turn these rules don't allow".into()).or_default() += 1;
                whole = false;
                break 'game;
            }
        }
        if !whole {
            continue;
        }
        for &g in &want {
            let pool_g = &pools[g - 1];
            if pool_g.is_empty() {
                continue;
            }
            let mut count = |x: &str| *tally.entry(format!("{g} {x}")).or_default() += 1;
            count("drawn");
            let (k, s, must) = &pool_g[rnd(pool_g.len())];
            let l = must[rnd(must.len())];
            let base = text(&s.multiverse().get_boards(true));
            let back = position_from_uci(&base).expect("own position");
            assert_eq!((back.hash(), back.get_present()), (s.hash(), s.get_present()), "{}", f[0]);
            let pieces = own(s, l);
            let mut cells = Vec::new();
            for kc in ['R', 'N', 'B'] {
                let of: Vec<i32> = pieces.iter().filter(|p| p.0 == kc).map(|p| p.1).collect();
                if of.is_empty() {
                    continue;
                }
                let sq = of[rnd(of.len())];
                let fen = without(s, l, sq, false);
                match sound(&fen) {
                    None => count(&format!("{kc} opens a king capture")),
                    Some(sn) => cells.push(format!(
                        "{{\"kind\":\"{kc}\",\"line\":{l},\"sq\":\"{}{}\",\"check\":{},\"fen\":\"{fen}\"}}",
                        (b'a' + (sq & 7) as u8) as char,
                        (sq >> 3) + 1,
                        sn.has_phantom_check()
                    )),
                }
            }
            if cells.is_empty() {
                continue;
            }
            count("kept");
            let later = seq[*k..].iter().max().copied().unwrap_or(0);
            println!(
                "{{\"id\":\"{}\",\"pool\":\"{pool}\",\"group\":{g},\"action\":{k},\"of\":{},\"black\":{},\"eval\":{},\"later_max\":{later},\"d\":{},\"base\":\"{base}\",\"cells\":[{}]}}",
                f[0],
                actions.len(),
                s.player(),
                evals[k - skip],
                describe(s, l),
                cells.join(",")
            );
        }
    }
    let mut t: Vec<_> = tally.into_iter().collect();
    t.sort();
    eprintln!("{t:?}");
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a[1].as_str() {
        "annotate" => annotate(&a[2]),
        "future" => future(&a[2], &a[3]),
        "build" => build(&a[2], a[3].parse().unwrap(), a[4].parse().unwrap(), &a[5], &a[6]),
        _ => panic!("annotate or future"),
    }
}
