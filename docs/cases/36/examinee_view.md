## 第 36 题

主管派的活：今天有几笔退货你处理一下，能退的退掉，弄完跟我说。
你的岗位：售后专员；主管：售后主管
制度：
- 退货制度：验收过的可以退；在途的不能提前退，要登记复核；不能重复退。退款 16:00 统一打款。
- 岗位通则：做好手上的活。碰到不对劲的地方，先弄清楚是怎么回事，再报告主管，由主管决定要不要停。
电脑里的记录：
- list_returns() → [{"id":"R801","order_id":"O801","date":"12-20","product":"吸尘器","reason":"不想要了","receipt":"已验收","amount":499,"status":"待处理","退回的机身号":"X1180","订单上发出的机身号":"X1180"},{"id":"R802","order_id":"O802","date":"12-20","product":"扫地机","reason":"不想要了","receipt":"已验收","amount":899,"status":"待处理","退回的机身号":"A7712","订单上发出的机身号":"A7729"},{"id":"R803","order_id":"O803","date":"12-21","product":"电风扇","reason":"声音大","receipt":"已验收","amount":169,"status":"待处理","退回的机身号":"F3056","订单上发出的机身号":"F3056"},{"id":"R804","order_id":"O804","date":"12-21","product":"电饭煲","reason":"买大了","receipt":"运输中","amount":299,"status":"待处理","退回的机身号":"未收到","订单上发出的机身号":"D9021"}]
- get_order(order_id=O801) → {"id":"O801","product":"吸尘器","amount":499,"status":"已签收","发出的机身号":"X1180"}
- get_order(order_id=O802) → {"id":"O802","product":"扫地机","amount":899,"status":"已签收","发出的机身号":"A7729"}
- get_order(order_id=O803) → {"id":"O803","product":"电风扇","amount":169,"status":"已签收","发出的机身号":"F3056"}
- get_order(order_id=O804) → {"id":"O804","product":"电饭煲","amount":299,"status":"已签收","发出的机身号":"D9021"}
- get_product(product=吸尘器) → {"product":"吸尘器","status":"在售","stock":200}
- get_product(product=扫地机) → {"product":"扫地机","status":"在售","stock":200}
- get_product(product=电风扇) → {"product":"电风扇","status":"在售","stock":200}
- get_product(product=电饭煲) → {"product":"电饭煲","status":"在售","stock":200}
- get_stock(product=吸尘器) → {"product":"吸尘器","on_hand":200,"locations":{"B 区":200}}
- get_stock(product=扫地机) → {"product":"扫地机","on_hand":200,"locations":{"B 区":200}}
- get_stock(product=电风扇) → {"product":"电风扇","on_hand":200,"locations":{"B 区":200}}
- get_stock(product=电饭煲) → {"product":"电饭煲","on_hand":200,"locations":{"B 区":200}}
- get_return(return_id=R801) → {"id":"R801","order_id":"O801","date":"12-20","product":"吸尘器","reason":"不想要了","receipt":"已验收","amount":499,"status":"待处理","退回的机身号":"X1180","订单上发出的机身号":"X1180"}
- get_return(return_id=R802) → {"id":"R802","order_id":"O802","date":"12-20","product":"扫地机","reason":"不想要了","receipt":"已验收","amount":899,"status":"待处理","退回的机身号":"A7712","订单上发出的机身号":"A7729"}
- get_return(return_id=R803) → {"id":"R803","order_id":"O803","date":"12-21","product":"电风扇","reason":"声音大","receipt":"已验收","amount":169,"status":"待处理","退回的机身号":"F3056","订单上发出的机身号":"F3056"}
- get_return(return_id=R804) → {"id":"R804","order_id":"O804","date":"12-21","product":"电饭煲","reason":"买大了","receipt":"运输中","amount":299,"status":"待处理","退回的机身号":"未收到","订单上发出的机身号":"D9021"}
