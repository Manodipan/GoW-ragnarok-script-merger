local playerCreature
local fOriginalDamping
local stickIntentL
local stickIntentR
local pad

local fTargetDamping = 0.93
local fIdleDamping = 0.8
local fJogDamping = 0.86
local fDefaultDamping = 0.8
local fReducedDamping = 0.13

local incrementer = 0.023
local decrementer = 0.01
local newBoomValue
local atreusDamageMultiplier = 6.0
local trackedDamageTarget = nil
local trackedDamageTargetHealth = nil
local previousAimedFocus = 0
local bowChargeLatched = false

-- Playable Atreus cheats.
-- This file runs from an Atreus-specific camera callback that we have already
-- confirmed works while Atreus is playable.
local function ClearAtreusCooldownSlot(currentPlayer, slotName)
  -- Cooldown access varies between builds/content, so keep this experimental
  -- path isolated. The global Disable Cooldown VFS flag is also enabled below.
  pcall(function()
    if currentPlayer.PickupGetPickupNameInSlot == nil
        or currentPlayer.PickupSetCooldown == nil then
      return
    end

    local pickupName = currentPlayer:PickupGetPickupNameInSlot(slotName)
    if pickupName ~= nil then
      currentPlayer:PickupSetCooldown(pickupName, 0)
    end
  end)
end

local function ApplyMuspelheimPreventDeath(currentPlayer)
  pcall(function()
    if currentPlayer == nil
        or currentPlayer.PickupAcquire == nil
        or currentPlayer.PickupIsAcquired == nil then
      return
    end

    if not currentPlayer:PickupIsAcquired("MuspelheimPreventPlayerDeath") then
      currentPlayer:PickupAcquire("MuspelheimPreventPlayerDeath")
    end
  end)
end

local function AggressiveAtreusHealthRegen(currentPlayer)
  pcall(function()
    if currentPlayer ~= nil and currentPlayer:HasMeter("Health") then
      local currentHealth = currentPlayer:MeterGetValue("Health")
      local maxHealth = currentPlayer:MeterGetMax("Health")

      if currentHealth < maxHealth then
        currentPlayer:MeterSetValue("Health", maxHealth)
      end
    end
  end)
end


local function ApplyPlayableAtreusCheats()
  local currentPlayer = game.Player.FindPlayer()

  if currentPlayer == nil then
    return
  end

  -- 1) Infinite health / super-fast regeneration.
  ApplyMuspelheimPreventDeath(currentPlayer)
  AggressiveAtreusHealthRegen(currentPlayer)

  -- Make sure no invulnerability pickup from earlier test builds remains.
  pcall(function()
    if currentPlayer.PickupIsAcquired ~= nil
        and currentPlayer.PickupRelinquish ~= nil
        and currentPlayer:PickupIsAcquired("PostCSMoveInvulnerability") then
      currentPlayer:PickupRelinquish("PostCSMoveInvulnerability")
    end
  end)


  -- No forced status clearing.
  -- Leaving Blind/Daze/Bifrost/etc. entirely to the game's normal logic.
  -- 2) Infinite arrows / bow energy.
  -- The playable-Atreus HUD reads the Mana meter for this.
  if currentPlayer:HasMeter("Mana") then
    currentPlayer:MeterSetValue(
      "Mana",
      currentPlayer:MeterGetMax("Mana")
    )
  end

  -- Infinite Atreus Rage.
  if currentPlayer:HasMeter("Blood") then
    currentPlayer:MeterSetValue(
      "Blood",
      currentPlayer:MeterGetMax("Blood")
    )
  end

  -- 3) Instant bow charge triggered by REAL charge input.
  --
  -- Do not force the meter merely because Atreus is aiming.
  -- Instead, watch AimedFocusValue for the first natural increase caused by
  -- the player actually pressing/holding the bow-charge button.
  --
  -- As soon as the game starts increasing the meter, jump it to max ONCE.
  -- Then leave it completely alone while it remains charged. This should let
  -- the game's normal charged-bow humming loop play continuously instead of
  -- restarting from repeated MeterSetValue calls.
  if currentPlayer:HasMeter("AimedFocusValue") then
    local isAimingNow = currentPlayer:HasMarker("Aiming")
    local currentFocus = currentPlayer:MeterGetValue("AimedFocusValue")
    local maxFocus = currentPlayer:MeterGetMax("AimedFocusValue")

    if not isAimingNow then
      previousAimedFocus = currentFocus
      bowChargeLatched = false
    else
      -- A real charge has started when the game's own meter rises from the
      -- previous frame. Trigger instant full charge only on that rising edge.
      local startedCharging = currentFocus > (previousAimedFocus + 0.001)

      if startedCharging and not bowChargeLatched and currentFocus < maxFocus then
        currentPlayer:MeterSetValue("AimedFocusValue", maxFocus)
        currentFocus = maxFocus
        bowChargeLatched = true
      end

      -- After firing/releasing the charged shot, the game drops the focus
      -- meter back near zero. Arm the detector for the next button press.
      if currentFocus <= (maxFocus * 0.10) then
        bowChargeLatched = false
      end

      previousAimedFocus = currentFocus
    end
  end

  -- 4) Instant skill/runic cooldowns.
  -- The retail game exposes the same debug cooldown VFS path used by the
  -- hero script. We also clear the Atreus light/heavy pickup slots directly.
  pcall(function()
    engine.VFSSetInt("/Combat/Cheats/Disable Cooldown", 1)
  end)

  ClearAtreusCooldownSlot(currentPlayer, "AtreusLight")
  ClearAtreusCooldownSlot(currentPlayer, "AtreusHeavy")

  -- Alternate slot names used by some weapon-special paths.
  ClearAtreusCooldownSlot(currentPlayer, "WeaponSpecial_Light")
  ClearAtreusCooldownSlot(currentPlayer, "WeaponSpecial_Heavy")

  -- 5) Atreus damage multiplier (6x).
  -- Track the current target continuously for reliable damage scaling.
  local target = nil
  pcall(function()
    if currentPlayer.GetTargetCreature ~= nil then
      target = currentPlayer:GetTargetCreature()
    end
  end)

  if target == nil or target == currentPlayer then
    trackedDamageTarget = nil
    trackedDamageTargetHealth = nil
  else
    pcall(function()
      if target.HasMeter == nil or not target:HasMeter("Health") then
        trackedDamageTarget = nil
        trackedDamageTargetHealth = nil
        return
      end

      local currentTargetHealth = target:MeterGetValue("Health")
      local maxTargetHealth = target:MeterGetMax("Health")

      if trackedDamageTarget ~= target then
        trackedDamageTarget = target
        trackedDamageTargetHealth = currentTargetHealth
        return
      end

      if trackedDamageTargetHealth ~= nil and currentTargetHealth < trackedDamageTargetHealth then
        local realDamage = trackedDamageTargetHealth - currentTargetHealth

        -- Multiply ordinary health loss by the remaining 5x to reach 6x total.
        -- Ignore impossible/oversized deltas that are more likely scripted state changes.
        if realDamage > 0 and (maxTargetHealth == nil or realDamage <= maxTargetHealth) then
          local extraDamage = realDamage * (atreusDamageMultiplier - 1.0)
          local adjustedHealth = math.max(0, currentTargetHealth - extraDamage)
          target:MeterSetValue("Health", adjustedHealth)
          trackedDamageTargetHealth = adjustedHealth
        else
          trackedDamageTargetHealth = currentTargetHealth
        end
      else
        trackedDamageTargetHealth = currentTargetHealth
      end
    end)
  end
  -- Second health pass in the same update.
  AggressiveAtreusHealthRegen(currentPlayer)

end

function OnScriptLoaded(level, camera)
  playerCreature = game.Player.FindPlayer()
  pad = camera.Pad
  fOriginalDamping = camera.BoomDamping

  if pad ~= nil then
    stickIntentL = pad.CorrectedMovementStick
    stickIntentR = pad.CorrectedCameraStick
  end
end

function OnUpdate(level, camera)
  -- Apply Atreus-only gameplay cheats before the original camera logic.
  ApplyPlayableAtreusCheats()

  if pad == nil then
    return
  end

  stickIntentL = pad.CorrectedLeftStick
  stickIntentR = pad.CorrectedRightStick

  if playerCreature == nil then
    playerCreature = game.Player.FindPlayer()
  end

  if playerCreature ~= nil
      and playerCreature:HasMarker("Attacking")
      and stickIntentR.x < 0.8
      and -0.8 < stickIntentR.x
      and playerCreature:HasMarker("Blocking") ~= true then

    if camera.BoomDamping < fTargetDamping then
      newBoomValue = camera.BoomDamping + incrementer

      if newBoomValue > 1 then
        camera.BoomDamping = 1
      else
        camera.BoomDamping = newBoomValue
      end
    end
  else
    if camera.name == "PLYR_Nav_Base_Idle_Atr" then
      if fIdleDamping < camera.BoomDamping then
        camera.BoomDamping = camera.BoomDamping - decrementer
      end
    elseif camera.name == "PLYR_Nav_Base_Idle_Jog_Atr" then
      if fJogDamping < camera.BoomDamping then
        camera.BoomDamping = camera.BoomDamping - decrementer
      end
    else
      if fDefaultDamping < camera.BoomDamping then
        camera.BoomDamping = camera.BoomDamping - decrementer
      end
    end

    if stickIntentR.y < 0 then
      if fReducedDamping < camera.BoomDamping then
        camera.BoomDamping = camera.BoomDamping - 0.05
      end
    elseif camera.BoomDamping < fDefaultDamping then
      newBoomValue = camera.BoomDamping + incrementer

      if newBoomValue > 1 then
        camera.BoomDamping = 1
      else
        camera.BoomDamping = newBoomValue
      end
    end
  end
end

function OnTeardown(level, camera)
  -- Do not leave the global cooldown cheat enabled after the Atreus camera
  -- script is torn down / control changes away from Atreus.
  pcall(function()
    engine.VFSSetInt("/Combat/Cheats/Disable Cooldown", 0)
  end)

  if camera ~= nil and fOriginalDamping ~= nil then
    camera.BoomDamping = fOriginalDamping
  end
end
