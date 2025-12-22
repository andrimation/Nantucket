
def generate_stop_loss_levels(lock_level_step, sell_trigger_minus, start_lock=10.0,max_lock=2500.0,lessThanZero=False):
    stop_loss_levels = {}

    level = 1
    lock = start_lock

    while lock <= max_lock:
        sell_trigger = lock - sell_trigger_minus
        if lessThanZero == False:
            stop_loss_levels[level] = {"lockPercent": lock, "sellTriggerPercent": sell_trigger}
        else:
            stop_loss_levels[level] = {"lockPercent": -lock, "buyTriggerPercent": -sell_trigger}
        level += 1
        lock += lock_level_step

    return stop_loss_levels

BTCtrailingLevels = generate_stop_loss_levels(2.0, 1.0 ,start_lock=2.5 )
BTCrailingBuyLevels = generate_stop_loss_levels(2.0, 1.0, start_lock=2.5, lessThanZero=True)

GoodAltcoinSellLevels = generate_stop_loss_levels(2.5, 2.0 ,start_lock=5.0 )
GoodAltcoinBuyLevels = generate_stop_loss_levels(2.5, 2.0 ,start_lock=5.0, lessThanZero=True)

trailingLevelsLongTerm = generate_stop_loss_levels(5.0, 4.8 )
trailingLevelsLongTermBuy = generate_stop_loss_levels(5.0, 4.8,start_lock=15, lessThanZero=True)
