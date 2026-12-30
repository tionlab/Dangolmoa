'use client';

import { useState } from 'react';
import { runTool } from '../../lib/api';

// 페이지 안에서 도메인 툴 하나를 바로 실행 (LLM 을 거치지 않음). run: {status, result, error}
export default function useToolRun(name) {
  const [run, setRun] = useState(null);
  const execute = async (args) => {
    setRun({ status: 'running' });
    try {
      const clean = Object.fromEntries(Object.entries(args).filter(([, v]) => v !== undefined && v !== ''));
      setRun({ status: 'done', result: await runTool(name, clean) });
    } catch (e) {
      setRun({ status: 'error', error: e.message });
    }
  };
  return [run, execute];
}
