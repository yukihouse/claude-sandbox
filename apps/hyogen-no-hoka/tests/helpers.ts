import { createState } from '../src/game/rules';
import type { Army, CastleDef, GameState, River, StageDef } from '../src/types';

/** A one-off stage built from just the castles (and optionally crevasses) a test needs. */
export function stage(castles: CastleDef[], extra: Partial<StageDef> = {}): StageDef {
  return {
    no: 'テスト',
    name: 'テスト',
    era: '2000–2001',
    win: 'テスト',
    terrain: 'glacier',
    bases: 'station',
    places: [],
    castles,
    rivers: [] as River[],
    ai: { interval: 4, greed: 1.2, focus: 1 },
    items: { reinforce: 1, gale: 1, wall: 1 },
    pre: [],
    post: [],
    ...extra,
  };
}

export function state(castles: CastleDef[], extra: Partial<StageDef> = {}): GameState {
  const S = createState(0, [stage(castles, extra)]);
  S.running = true;
  return S;
}

/** The player's base 0 facing the enemy's base 1, one world unit apart, with 10 troops each. */
export function twoBases(extra: Partial<StageDef> = {}): GameState {
  return state(
    [
      [0, 0, 1, 1, 10],
      [1, 0, 2, 1, 10],
    ],
    extra,
  );
}

/** `n` troops of `owner` at (x, y), marching to the base with id `to`. */
export function army(owner: Army['owner'], n: number, to: number, x = 0, y = 0): Army {
  return { owner, n, to, x, y };
}
