export type GuideAction = { target: string; value: string };
export const profilePages: Record<string, string> = {
  works: "作品", favorites: "收藏", history: "创作历史", account: "账号管理",
};
export const guidePages: Record<string, string> = {
  ...profilePages, gallery: "奶娃表情包", motion: "图片动起来", replace: "视频换人",
  transfer: "动作跟拍", trimGif: "仅截取动图", trimMp4: "裁剪 MP4",
  draft: "填入动作描述", search: "搜索图库",
};

export function link(target: string) {
  if (target === "gallery" || Object.hasOwn(profilePages, target)) return "#" + target;
  if (target === "motion") return "#gif";
  if (target === "replace" || target === "transfer") return "#" + target;
}
