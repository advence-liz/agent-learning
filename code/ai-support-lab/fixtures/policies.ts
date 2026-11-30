export const policies = [
  { id: 'returns', title: '退货规则', version: '2026-01', keywords: ['退货', '拆封', '七天'], text: '签收后 7 天内，商品未拆封且配件齐全，可申请退货；质量问题请转人工核验。' },
  { id: 'shipping', title: '发货规则', version: '2026-01', keywords: ['发货', '物流', '运费'], text: '现货订单一般在付款后 2 个工作日内发货。具体进度请查询你的订单。' },
  { id: 'invoice', title: '发票规则', version: '2026-01', keywords: ['发票', '开票'], text: '订单完成后，可在订单详情申请电子发票，开票抬头由用户填写。' },
] as const;
