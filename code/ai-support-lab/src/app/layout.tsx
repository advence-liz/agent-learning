import './style.css';
import type { ReactNode } from 'react';
export const metadata = { title: '售后服务实验室', description: '可运行的 AI 客服课程案例' };
export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="zh-CN"><body>{children}</body></html>;
}
