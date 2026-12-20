type Move = [name: string, dose: string, cue: string, video?: string];

const moves = {
  walk: ["Brisk walk", "2 min", "Start gently and let your breathing rise."],
  ankles: ["Ankle rocks", "10 / side", "Keep the heel down as the knee tracks over the toes.", "hJtARZbOTDU"],
  calves: ["Standing calf raises", "12", "Rise on both feet and lower slowly.", "k8ipHzKeAkQ"],
  swings: ["Leg swings", "10 each way / side", "Hold a rail. Swing forward and back, then sideways without twisting.", "tHUqcRCH1E4"],
  circles: ["Hip circles", "8 each way", "Use small, comfortable circles.", "OvJMG4_nMFc"],
  march: ["Standing march", "10 / side", "Stay tall and balance briefly on the supporting leg.", "oeBQGTG-HME"],
  squat: ["Quarter wall squat", "10", "Keep both feet planted and bend only a little.", "tloL0ZiDN3g"],
  bridge: ["Glute bridge", "10", "Squeeze the glutes and stop before the lower back arches.", "tqp5XQPpTxY"],
  bird: ["Bird dog", "5 / side", "Reach long with opposite limbs. Keep both hips level.", "SlNTXO1fD9c"],
  reverse: ["Reverse lunge", "5 / side", "Step back gently. Use support or shorten the step if needed.", "xrPteyQLGAo"],
  soleus: ["Bent-knee calf raises", "12", "Keep knees slightly bent to emphasize the soleus.", "YmxlCMme700"],
  balance: ["Single-leg balance", "20 s / side", "Stand near support. Keep the pelvis level.", "7SF7AYh2_Yw"],
  dead: ["Dead bug", "6 / side", "Exhale as you reach. Shorten the lever if your back arches.", "8NBNM8haZx0"],
  plank: ["Side plank from knees", "20 s / side", "Elbow under shoulder. Keep head, trunk and thighs aligned.", "lvpPNjRQONQ"],
  hip: ["Supported hip abduction", "12 / side", "Move the leg sideways without leaning or rotating.", "WmOeBJ5j_A4"],
  shin: ["Wall tibialis raises", "15", "Keep heels down and lift your toes under control.", "gW0fVWA0Uko"],
  step: ["Low lateral step-down", "8 / side", "Tap the free heel lightly. Control the descent.", "guyyNhsItzI"],
  split: ["Bodyweight split squat", "8 / side", "Stay in a comfortable range. Use support as needed.", "UwL1la6NMEk"],
  foot: ["Short foot", "8 × 5 s / side", "Draw the ball of the foot toward the heel without curling the toes.", "DoEIW4Y8MEo"],
  cat: ["Cat-camel", "6", "Move gently through a comfortable range.", "JJkjIKlimW8"],
  book: ["Open book", "6 / side", "Turn your rib cage while keeping your knees together.", "rDviWORCWEw"],
  wall: ["Wall slides", "10", "Slide up only as far as you can without flaring the ribs.", "Eaj_NG5_hIo"],
  band: ["Band pull-aparts", "12", "Use a light band. Avoid shrugging.", "kZNeqj-wtE0"],
  bike: ["Easy bike", "3 min", "Use low resistance. Row only if comfortable."],
  rotate: ["90/90 hip switches", "1 min", "Support yourself with your hands. Avoid forcing rotation.", "m51AZSXMvEA"],
  rock: ["Adductor rock-backs", "1 min", "Rock back gently until you feel a light inner-thigh stretch.", "uZyLZDxcD38"],
  flexor: ["Half-kneeling hip flexor stretch", "1 min", "Keep the ribs down. Move the hips forward slightly.", "mzPvzMivukw"],
  stretch: ["Calf stretch", "1 min", "Keep the rear heel down. Avoid bouncing.", "y01ri_43G50"],
  breathe: ["Relaxed breathing", "1 min", "Relax the shoulders and breathe slowly into your lower ribs.", "9jpchJcKivk"],
  jog: ["Very easy jog", "10–12 min", "Start conversationally and let your stride settle."],
  drills: ["A-march, A-skips and ankling", "2 min", "March first. Keep skips low and ankle steps quick. Stay with marching if uncomfortable.", "treKf-2w4Q8"],
  strides: ["Progressive strides", "3 × 15 s", "Build smoothly toward 5K effort. Jog 45–60 s between. No sprinting."],
  station: ["Station rehearsal", "2–3 min", "Rehearse a few easy pulls, squats and carries with light equipment if available. Leave the legs fresh."],
} satisfies Record<string, Move>;

type Exercise = keyof typeof moves;
type Set = Exercise | [Exercise, string];
type Routine = {
  title: string;
  time: string;
  why: string;
  sets: Set[];
  videos?: [string, string][];
  after?: boolean;
};

const easy: Set[] = ["walk", "ankles", "calves", "swings", "circles", "march", "squat"];
const short: Set[] = [["ankles", "6 / side"], ["swings", "5 each way / side"], ["march", "6 / side"]];
const open: Set[] = [["jog", "5 min"], ...short, "wall", "station"];

export const library: Record<string, Routine> = {
  easy: {
    title: "Easy run", time: "5–7 min",
    why: "Prepare the ankles and hips without tiring your legs. Start the first five minutes of the planned run extra slowly. On a split day, do this just before the run.",
    sets: easy,
    videos: [["Bupa · 5 min", "CGQqj-OOfHY"], ["Standing only · 5 min", "L5MadhSA8MY"]],
  },
  long: {
    title: "Long run", time: "8–10 min",
    why: "Check how the back, hips and calves feel before committing to a longer run. Outdoors, substitute supported hip extensions and marching for the floor exercises.",
    sets: [...easy, "bridge", "bird", "reverse", "soleus", "balance"],
  },
  quality: {
    title: "Threshold and intervals", time: "18–22 min total",
    why: "Replace the listed warm-up with this sequence. The easy jog is included. Add speed only if your stride feels normal. Follow the main set and cooldown as written.",
    sets: ["jog", ...short, "reverse", "calves", "drills", "strides"],
  },
  gym: {
    title: "Strength and Open skills", time: "10–12 min",
    why: "Prepare the trunk and shoulders before loading them. Rehearse each lift unloaded, then ramp gradually. If pressing is prescribed, use a stick then a light bar, at most 20 kg and at least four reps in reserve. Skip it if you arch or feel pain.",
    sets: ["bike", "cat", "bird", "dead", "bridge", "book", "wall", "band", "squat"],
  },
  diagnostic: {
    title: "Open rehearsal", time: "10 min included",
    why: "Use the scheduled warm-up slot for this sequence. Keep station practice light so you can compare the measured rounds.",
    sets: open,
  },
  halfRace: {
    title: "Valdivia race preparation", time: "12–15 min",
    why: "Use familiar movements only. Keep strides relaxed, finish before entering the corral and shorten the jog in heat. This sits outside your race time.",
    sets: [["jog", "8–10 min"], ...short, ["strides", "2 × 15 s if familiar"]],
  },
  openRace: {
    title: "Santiago race preparation", time: "10–12 min",
    why: "Use the warm-up area before your wave. Rehearse movement patterns without heavy sleds or fatigue. Allow time for check-in. Race time excludes this preparation.",
    sets: open,
  },
  core: {
    title: "A · Core and glutes", time: "15–20 min", after: true,
    why: "Two rounds after training. Practise keeping the trunk and pelvis steady as the limbs move. Rest 30–60 s as needed and leave 4–5 reps in reserve.",
    sets: [["bird", "6 × 5 s / side"], ["bridge", "12 × 3 s"], "plank", ["dead", "8 / side"], "hip", ["balance", "30 s / side"]],
  },
  legs: {
    title: "B · Running durability", time: "15–20 min", after: true,
    why: "Two easy rounds if recovered. Train the calves at two knee angles and control each descent. Rest 30–60 s. Skip step-downs and split squats if the glute is uncomfortable. After trekking, skip the whole routine if still sore.",
    sets: [["calves", "15"], ["soleus", "15"], "shin", "step", "split", "foot"],
  },
  mobility: {
    title: "C · Evening mobility", time: "10 min", after: true,
    why: "One minute per movement, split equally between sides. Use a gentle range to explore stiffness after sitting. Stop short of pain.",
    sets: ["cat", "book", "wall", "rotate", "rock", "flexor", "ankles", "stretch", ["squat", "Gentle supported holds"], "breathe"],
  },
  travel: {
    title: "Travel mobility", time: "3 min", after: true,
    why: "A short movement break when space allows. Use support and stay comfortable.",
    sets: [["walk", "1 min"], ["ankles", "30 s / side"], "breathe"],
  },
};

export function movements(id: string): Move[] {
  return library[id].sets.map((set) => {
    const [key, dose] = typeof set === "string" ? [set, undefined] : set;
    const [name, fallback, cue, video] = moves[key];
    return [name, dose ?? (id === "mobility" ? "1 min" : fallback), cue, video];
  });
}
