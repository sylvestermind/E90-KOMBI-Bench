-- Enhanced Universal SimHub Telemetry Protocol for BeamNG.drive (BMW E90 KOMBI & All Cars)
-- Compatible with SimHub UDP port 9999 (official simhub_telemetry FFI struct) while fixing:
--   1. Universal car support (ICE, Diesel, Hybrid, EV, Air-cooled, Trucks, Mods — no watertemp gate!)
--   2. Real instant fuel/energy consumption rate (uL/s -> E90 MPG gauge) in reserved_3
--   3. Full lamps, Check-Engine, Cruise Target (km/h), Ignition level (0..3), ESC-off & Doors/Hood/Trunk in reserved_1..4
--   4. Steady stalk turn signals (signal_left_input/signal_right_input) so external CAN blinkers never stutter

local M = {}
local function getAddress()        return tostring(settings.getValue("protocols_simhubextras_address") or "127.0.0.1") end
local function getPort()           return tonumber(settings.getValue("protocols_simhubextras_port")) or 9999 end
local function getMaxUpdateRate()  return tonumber(settings.getValue("protocols_simhubextras_maxUpdateRate")) or 100 end

local function init()
  log("I", "", "SimHub E90 Universal extras initialized (port :" .. tostring(getPort()) .. " address :" .. getAddress() ..")")
  accelerationSmoothingX = settings.getValue("motionSimAccelerationSmoothingX") or 30
  accelerationSmoothingY = settings.getValue("motionSimAccelerationSmoothingY") or 30
  accelerationSmoothingZ = settings.getValue("motionSimAccelerationSmoothingZ") or 30
  accXSmoother = newExponentialSmoothing(accelerationSmoothingX)
  accYSmoother = newExponentialSmoothing(accelerationSmoothingY)
  accZSmoother = newExponentialSmoothing(accelerationSmoothingZ)
end

local function isPhysicsStepUsed()
  return false -- Graphics step (up to 100 Hz) avoids physics overhead while keeping smooth 60 Hz gauges
end

local lastSimHubFrameData = nil
local abs = math.abs
local floor = math.floor
local max = math.max
local min = math.min
local ffi = require("ffi")
local bit = require("bit")
local moTimer = (HighPerfTimer or hptimer)()

local timeStamp = 0
local accX, accY, accZ = 0, 0, 0
local accelerationSmoothingX = nil
local accelerationSmoothingY = nil
local accelerationSmoothingZ = nil
local accXSmoother = nil
local accYSmoother = nil
local accZSmoother = nil
local prevFuelVol = nil
local smoothFuelUlSec = 0

local function sternary(cond, T, F)
  if cond then return T else return F end
end

local function getStructDefinition()
  return [[
      // Exact official SimHub simhub_telemetry FFI struct layout (parsed by SimHub LFSReader.dll)
      char magic[8];
      float timeStamp;

      char vehicleName[256];
      char vehicleModel[256];
      char vehicleConfig[256];

      float idle_rpm;
      float max_rpm;
      int gear;
      int max_gears;
      int gearboxGrinding;

      float speed;           // M/S
      float rpm;             // RPM
      float turbo;           // BAR
      float turboMax;        // BAR
      float engTemp;         // C
      float fuel;            // 0 to 1
      float oilTemp;         // C
      float waterTemp;
      float fuelCapacity;
      float fuelVolume;
      float engineLoad;
      int ignitionOn;

      // lights
      int light_HighBeam;
      int light_Parkingbrake;
      int light_Signal_L;
      int light_Signal_R;
      int light_Abs;
      int light_Oil;
      int light_EngineRunning;
      int light_TC;
      int light_Shift;
      int light_HazardEnabled;

      int light_LowHighBeam;
      int light_LowBeam;
      int light_Fog;

      // Inputs
      float input_throttle;
      float input_brake;
      float input_clutch;
      float input_parkingBrake;
      float input_steeringPercent;

      // Motion
      float posX;
      float posY;
      float posZ;
      float velX;
      float velY;
      float velZ;
      float accX;
      float accY;
      float accZ;
      float upVecX;
      float upVecY;
      float upVecZ;
      float forwardVecX;
      float forwardVecY;
      float forwardVecZ;
      float rollPos;
      float pitchPos;
      float yawPos;
      float rollRate;
      float pitchRate;
      float yawRate;
      float rollAcc;
      float pitchAcc;
      float yawAcc;

      // Suspensions
      float suspension_position_fl;
      float suspension_position_fr;
      float suspension_position_rl;
      float suspension_position_rr;
      float suspension_velocity_fl;
      float suspension_velocity_fr;
      float suspension_velocity_rl;
      float suspension_velocity_rr;
      float suspension_acceleration_fl;
      float suspension_acceleration_fr;
      float suspension_acceleration_rl;
      float suspension_acceleration_rr;

      float wheel_slip_fl;
      float wheel_slip_fr;
      float wheel_slip_rl;
      float wheel_slip_rr;
      float wheel_RPS_fl;
      float wheel_RPS_fr;
      float wheel_RPS_rl;
      float wheel_RPS_rr;
      float wheel_speed_fl;
      float wheel_speed_fr;
      float wheel_speed_rl;
      float wheel_speed_rr;

      int wheel_isRubberTire_fl;
      int wheel_isRubberTire_fr;
      int wheel_isRubberTire_rl;
      int wheel_isRubberTire_rr;

      int wheel_contactMaterial_fl;
      int wheel_contactMaterial_fr;
      int wheel_contactMaterial_rl;
      int wheel_contactMaterial_rr;

      int wheel_isDeflated_fl;
      int wheel_isDeflated_fr;
      int wheel_isDeflated_rl;
      int wheel_isDeflated_rr;

      float wheel_contactDepth_fl;
      float wheel_contactDepth_fr;
      float wheel_contactDepth_rl;
      float wheel_contactDepth_rr;

      float brake_surfaceTemperature_fl;
      float brake_surfaceTemperature_fr;
      float brake_surfaceTemperature_rl;
      float brake_surfaceTemperature_rr;
      float brake_coreTemperature_fl;
      float brake_coreTemperature_fr;
      float brake_coreTemperature_rl;
      float brake_coreTemperature_rr;

      int check;

      // Extended BMW E90 KOMBI channels exposed cleanly via SimHub reserved_1..4:
      float reserved_1; // Bitmask: extended lamps, warnings, doors, hood, trunk, ignitionLevel
      float reserved_2; // Cruise Control target speed (km/h)
      float reserved_3; // Instantaneous fuel rate (uL/s -> drives MPG needle)
      float reserved_4; // Unified Fuel / EV Battery % (0..100)
  ]]
end

local function reset()
  prevFuelVol = nil
  smoothFuelUlSec = 0
  lastSimHubFrameData = {
    suspension_position_fl = 0,
    suspension_position_fr = 0,
    suspension_position_rl = 0,
    suspension_position_rr = 0,
    suspension_velocity_fl = 0,
    suspension_velocity_fr = 0,
    suspension_velocity_rl = 0,
    suspension_velocity_rr = 0,
    rollRate = 0,
    pitchRate = 0,
    yawRate = 0
  }
  if accXSmoother ~= nil then accXSmoother:reset() end
  if accYSmoother ~= nil then accYSmoother:reset() end
  if accZSmoother ~= nil then accZSmoother:reset() end
end

local function fitWheelName(wheelName)
  if wheelName == 'RL1' then return 'RL' end
  if wheelName == 'RR1' then return 'RR' end
  return wheelName
end

local function toSuspensionPosition(invQuat, wheel)
  if wheel ~= nil and obj and wheel.node1 then
    local wheelPos = invQuat * vec3(obj:getNodePosition(wheel.node1))
    return wheelPos.z * 10
  end
  return 0
end

local function getLastSlip(wheelRotator) return wheelRotator and (wheelRotator.lastSlip or 0) or 0 end
local function getIsDeflated(wheelRotator) return (wheelRotator and wheelRotator.isTireDeflated) and 1 or 0 end
local function getWheelSpeed(wheel) return wheel and abs((wheel.angularVelocity or 0) * (wheel.radius or 0)) or 0 end
local function getWheelRPS(wheel) return wheel and abs((wheel.angularVelocity or 0) / 6.28318530718) or 0 end

local function getWheelsByName()
  local res = {}
  if wheels and wheels.wheels then
    for _, wheel in pairs(wheels.wheels) do res[fitWheelName(wheel.name)] = wheel end
  end
  return res
end

local function getWheelsRotatorByName()
  local res = {}
  if wheels and wheels.wheelRotators and wheels.wheelRotatorCount then
    for i = 0, wheels.wheelRotatorCount - 1 do
      local w = wheels.wheelRotators[i]
      if w then res[fitWheelName(w.name)] = w end
    end
  end
  return res
end

local function getContactMaterial(cd) return cd and (cd.contactMaterial or 0) or 0 end
local function getContactDepth(cd) return cd and (cd.contactDepth or -1) or -1 end
local function getIsRubberTire(cd) return (cd and cd.isRubberTire) and 1 or 0 end

local function getWheelsContactDataByName()
  local res = {}
  if wheels and wheels.wheels then
    for _, wd in pairs(wheels.wheels) do
      local mat, mat2 = wd.contactMaterialID1 or 0, wd.contactMaterialID2 or 0
      if mat == 4 then mat, mat2 = mat2, mat end
      res[fitWheelName(wd.name)] = {
        isRubberTire = (mat2 == 4 and wd.hasTire),
        contactMaterial = mat,
        contactDepth = wd.contactDepth or -1
      }
    end
  end
  return res
end

local function isVehicleReady()
  if not electrics or not electrics.values then return false end
  -- Universal check: works for ICE, Diesel, Hybrid, Electric Vehicles, Air-Cooled, Trucks, and Mods
  return (electrics.values.watertemp ~= nil)
      or (electrics.values.rpm ~= nil)
      or (electrics.values.wheelspeed ~= nil)
      or (electrics.values.airspeed ~= nil)
end

local function getThermal(wheelName, valueName)
  if electrics and electrics.values and electrics.values.wheelThermals then
    local wheel = electrics.values.wheelThermals[wheelName]
    if wheel ~= nil then return wheel[valueName] or -1 end
  end
  return -1
end

local function bval(v)
  if v == true then return true end
  if type(v) == "number" and v > 0 then return true end
  return false
end

local function getEngineDamageWarn()
  if not damageTracker or not damageTracker.getDamage then return false, false end
  local checkEng =
    damageTracker.getDamage("engine", "mildOverTorqueDamage") or
    damageTracker.getDamage("engine", "mildOverrevDamage") or
    damageTracker.getDamage("engine", "overRevDanger") or
    damageTracker.getDamage("engine", "overTorqueDanger") or
    damageTracker.getDamage("engine", "pistonRingsDamaged") or
    damageTracker.getDamage("engine", "headGasketDamaged") or
    damageTracker.getDamage("engine", "exhaustBroken") or
    damageTracker.getDamage("engine", "turbochargerDamaged") or
    damageTracker.getDamage("engine", "engineReducedTorque") or
    damageTracker.getDamage("engine", "engineDisabled") or
    damageTracker.getDamage("engine", "engineLockedUp") or
    damageTracker.getDamage("engine", "engineHydrolocked") or
    damageTracker.getDamage("engine", "blockMelted")
  local oilOrCrit =
    damageTracker.getDamage("engine", "oilStarvation") or
    damageTracker.getDamage("engine", "oilHot") or
    damageTracker.getDamage("engine", "rodBearingsDamaged") or
    damageTracker.getDamage("engine", "engineDisabled") or
    damageTracker.getDamage("engine", "engineLockedUp")
  return checkEng, oilOrCrit
end

local function fillStruct(o, dtSim)
  local dt = moTimer:stopAndReset() / 1000
  if dt <= 0.0001 then dt = 0.016 end
  timeStamp = timeStamp + dt

  accelerationSmoothingX = settings.getValue("motionSimAccelerationSmoothingX") or 30
  accelerationSmoothingY = settings.getValue("motionSimAccelerationSmoothingY") or 30
  accelerationSmoothingZ = settings.getValue("motionSimAccelerationSmoothingZ") or 30
  accXSmoother = accXSmoother or newExponentialSmoothing(accelerationSmoothingX)
  accYSmoother = accYSmoother or newExponentialSmoothing(accelerationSmoothingY)
  accZSmoother = accZSmoother or newExponentialSmoothing(accelerationSmoothingZ)
  lastSimHubFrameData = lastSimHubFrameData or {
    suspension_position_fl = 0, suspension_position_fr = 0,
    suspension_position_rl = 0, suspension_position_rr = 0,
    suspension_velocity_fl = 0, suspension_velocity_fr = 0,
    suspension_velocity_rl = 0, suspension_velocity_rr = 0,
    rollRate = 0, pitchRate = 0, yawRate = 0
  }

  if not playerInfo or not playerInfo.firstPlayerSeated then return end
  if not isVehicleReady() then return end

  local accXRaw = -obj:getSensorX()
  local accYRaw = -obj:getSensorY()
  local accZRaw = -obj:getSensorZ()
  accX = accelerationSmoothingX > 0 and accXSmoother:get(accXRaw) or accXRaw
  accY = accelerationSmoothingY > 0 and accYSmoother:get(accYRaw) or accYRaw
  accZ = accelerationSmoothingZ > 0 and accZSmoother:get(accZRaw) or accZRaw

  local ev = electrics.values

  o.magic = "magic"
  o.timeStamp = timeStamp
  o.check = 128

  o.vehicleName = (v and v.data and v.data.information and v.data.information.name) or ""
  o.vehicleModel = (v and v.config and v.config.model) or ""
  o.vehicleConfig = (v and v.config and v.config.partConfigFilename) or ""

  -- Universal powertrain discovery (ICE + EV + mods)
  local isEV = false
  local engine = powertrain and powertrain.getDevice and powertrain.getDevice("mainEngine")
  local idleRpm, maxRpm = 750, 7000
  if engine ~= nil then
    idleRpm = engine.idleRPM or 750
    maxRpm = engine.maxRPM or 7000
  elseif powertrain and powertrain.getDevicesByType then
    local motors = powertrain.getDevicesByType("electricMotor")
    if motors and #motors > 0 then
      isEV = true
      idleRpm = 0
      maxRpm = motors[1].maxRPM or 12000
    end
  end
  o.idle_rpm = idleRpm
  o.max_rpm = maxRpm

  local gearbox = powertrain and powertrain.getDevice and powertrain.getDevice("gearbox")
  if gearbox ~= nil then
    o.max_gears = gearbox.maxGearIndex or 0
    o.gearboxGrinding = gearbox.isGrindingShift or 0
  else
    o.max_gears = 6
    o.gearboxGrinding = 0
  end

  local curRpm = max(0, ev.rpm or ev.motorRPM or 0)
  local vel = obj:getVelocity()
  local curSpd = ev.wheelspeed or ev.airspeed or (vel and vel:length()) or 0

  local ignLevel = ev.ignitionLevel
  if ignLevel == nil then
    ignLevel = (bval(ev.engineRunning) or curRpm > 50 or curSpd > 0.5) and 3 or (bval(ev.ignition) and 2 or 0)
  elseif (bval(ev.engineRunning) or curRpm > 50 or curSpd > 0.5) and ignLevel >= 1 then
    ignLevel = 3
  end

  local lightsState = ev.lights_state or ev.lights or 0
  local lowBeam = bval(ev.lowbeam) or bval(ev.lowhighbeam) or (lightsState >= 1)
  local highBeam = bval(ev.highbeam) or (lightsState >= 2)
  local fogState = ev.fog or 0
  local frontFog = (fogState >= 1) or ((ev.foglight_filament or 0) > 0.5)
  local rearFog = (fogState >= 2)

  -- Steady turn-signal state when available so CAN cluster flasher stays clean
  local sigL = bval(ev.signal_left_input) or bval(ev.signal_L)
  local sigR = bval(ev.signal_right_input) or bval(ev.signal_R)
  local hazOn = bval(ev.hazard_enabled) or bval(ev.hazard)
  local handbrake = bval(ev.parkingbrake) or bval(ev.parkingbrakelight) or ((ev.parkingbrake_input or 0) > 0.1)
  local brakeLight = bval(ev.brakelights) or ((ev.brake or 0) > 0.08)

  o.light_HighBeam = highBeam and 1 or 0
  o.light_Parkingbrake = handbrake and 1 or 0
  o.light_Signal_L = sigL and 1 or 0
  o.light_Signal_R = sigR and 1 or 0
  o.light_Abs = (bval(ev.absActive) or bval(ev.isABSBrakeActive) or bval(ev.abs)) and 1 or 0

  local engDmg, oilDmg = getEngineDamageWarn()
  local oilWarn = bval(ev.oil) or bval(ev.lowoil) or oilDmg
  o.light_Oil = oilWarn and 1 or 0
  o.light_EngineRunning = (bval(ev.engineRunning) or curRpm > 50) and 1 or (isEV and ignLevel >= 2 and 1 or 0)

  -- Separate active DSC/TC intervention (CC-ID 215, triggers chime/flash) from static ESC/TCS Off (CC-ID 673, silent)
  local escActiveNow = bval(ev.escActive) or bval(ev.tcsActive) or bval(ev.isTCBrakeActive) or bval(ev.isYCBrakeActive)
  local escVal = escActiveNow and 1 or 0
  local escOff = (ev.esc == -1) or (bval(ev.hasESC) and (((ev.esc or 0) > 0) or ((ev.tcs or 0) > 0)) and not escActiveNow)
  o.light_TC = escVal

  local shiftNow = bval(ev.shouldShift) or (maxRpm > 1200 and curRpm >= (maxRpm * 0.93))
  o.light_Shift = shiftNow and 1 or 0
  o.light_HazardEnabled = hazOn and 1 or 0
  o.light_LowHighBeam = bval(ev.lowhighbeam) and 1 or ((lowBeam or highBeam) and 1 or 0)
  o.light_LowBeam = lowBeam and 1 or 0
  o.light_Fog = frontFog and 1 or 0

  -- Fuel / EV battery universal resolution
  local fuelRatio = ev.fuel
  local fuelCap = ev.fuelCapacity or 0
  local fuelVol = ev.fuelVolume or 0
  if (fuelRatio == nil or isEV) and energyStorage and energyStorage.getStorages then
    local okEs, storages = pcall(energyStorage.getStorages)
    if okEs and storages then
      local totalCap, totalRem = 0, 0
      for _, st in pairs(storages) do
        if st and (st.type == "fuelTank" or st.type == "electricBattery") then
          if st.type == "electricBattery" then isEV = true end
          local cap = st.capacity or 0
          local rem = st.remainingVolume or (cap * (st.remainingRatio or 0))
          totalCap = totalCap + cap
          totalRem = totalRem + rem
        end
      end
      if totalCap > 0 then
        fuelRatio = totalRem / totalCap
        fuelCap = totalCap
        fuelVol = totalRem
      end
    end
  end
  if fuelRatio == nil then fuelRatio = 0.5 end
  fuelRatio = max(0, min(1, fuelRatio))

  -- Instant fuel consumption uL/s for E90 econometer (MPG needle)
  local instUlSec = 0
  if fuelVol > 0 and prevFuelVol ~= nil and fuelVol <= prevFuelVol then
    local dLiters = prevFuelVol - fuelVol
    local rawUlSec = (dLiters * 1000000.0) / dt
    if rawUlSec >= 0 and rawUlSec < 35000 then
      instUlSec = rawUlSec
    end
  end
  if instUlSec <= 1 then
    local engLoad = ev.engineLoad or ev.throttle or 0
    if bval(ev.ignition) or ignLevel >= 2 then
      if isEV then
        instUlSec = engLoad * 6500
      else
        local spdKmh = (ev.wheelspeed or ev.airspeed or 0) * 3.6
        instUlSec = ((curRpm / max(1, maxRpm)) * engLoad * 9000) + (spdKmh * engLoad * 18)
      end
    end
  end
  prevFuelVol = fuelVol
  smoothFuelUlSec = (smoothFuelUlSec * 0.65) + (instUlSec * 0.35)

  local wTemp = ev.watertemp
  local oTemp = ev.oiltemp
  if wTemp == nil then wTemp = oTemp or (isEV and (ignLevel >= 2 and 38 or 20) or (ignLevel >= 2 and 88 or 20)) end
  if oTemp == nil then oTemp = wTemp end

  o.gear = (ev.gearIndex or 0) + 1
  o.speed = ev.wheelspeed or ev.airspeed or 0
  o.rpm = curRpm
  o.turbo = (ev.boost or 0) / 14.504
  o.turboMax = (ev.boostMax or 0) / 14.504
  o.engTemp = wTemp
  o.fuel = fuelRatio
  o.fuelCapacity = fuelCap
  o.fuelVolume = fuelVol
  o.oilTemp = oTemp
  o.waterTemp = wTemp
  o.engineLoad = ev.engineLoad or 0
  o.ignitionOn = (ignLevel >= 2 or bval(ev.ignition)) and 1 or 0

  -- Inputs
  o.input_throttle = ev.throttle or 0
  o.input_brake = ev.brake or 0
  o.input_clutch = ev.clutch or 0
  o.input_parkingBrake = ev.parkingbrake or 0
  o.input_steeringPercent = (input and input.steering) or 0

  -- Motion
  o.posX, o.posY, o.posZ = obj:getPositionXYZ()
  local velocity = obj:getVelocity()
  o.velX, o.velY, o.velZ = velocity.x, velocity.y, velocity.z
  o.accX, o.accY, o.accZ = accX, accY, accZ

  local upVector = obj:getDirectionVectorUp()
  local vectorForward = obj:getDirectionVector()
  local quat = quatFromDir(vectorForward, upVector)
  local euler = quat:toEulerYXZ()
  o.upVecX, o.upVecY, o.upVecZ = upVector.x, upVector.y, upVector.z
  o.forwardVecX, o.forwardVecY, o.forwardVecZ = vectorForward.x, vectorForward.y, vectorForward.z

  local rollRate = obj:getRollAngularVelocity()
  local pitchRate = obj:getPitchAngularVelocity()
  local yawRate = obj:getYawAngularVelocity()
  o.rollPos, o.pitchPos, o.yawPos = -euler.z, -euler.y, euler.x
  o.rollRate, o.pitchRate, o.yawRate = rollRate, pitchRate, yawRate
  o.rollAcc = (rollRate - lastSimHubFrameData.rollRate) / dt
  o.pitchAcc = (pitchRate - lastSimHubFrameData.pitchRate) / dt
  o.yawAcc = (yawRate - lastSimHubFrameData.yawRate) / dt

  -- Wheels & Suspensions
  local invQuat = quat:inversed()
  local wheelRotatorsByName = getWheelsRotatorByName()
  local wheelsByName = getWheelsByName()
  local wheelsContactByName = getWheelsContactDataByName()

  o.suspension_position_fl = toSuspensionPosition(invQuat, wheelsByName["FL"])
  o.suspension_position_fr = toSuspensionPosition(invQuat, wheelsByName["FR"])
  o.suspension_position_rl = toSuspensionPosition(invQuat, wheelsByName["RL"])
  o.suspension_position_rr = toSuspensionPosition(invQuat, wheelsByName["RR"])

  o.suspension_velocity_fl = (o.suspension_position_fl - lastSimHubFrameData.suspension_position_fl) / dt
  o.suspension_velocity_fr = (o.suspension_position_fr - lastSimHubFrameData.suspension_position_fr) / dt
  o.suspension_velocity_rl = (o.suspension_position_rl - lastSimHubFrameData.suspension_position_rl) / dt
  o.suspension_velocity_rr = (o.suspension_position_rr - lastSimHubFrameData.suspension_position_rr) / dt

  o.suspension_acceleration_fl = (o.suspension_velocity_fl - lastSimHubFrameData.suspension_velocity_fl) / dt
  o.suspension_acceleration_fr = (o.suspension_velocity_fr - lastSimHubFrameData.suspension_velocity_fr) / dt
  o.suspension_acceleration_rl = (o.suspension_velocity_rl - lastSimHubFrameData.suspension_velocity_rl) / dt
  o.suspension_acceleration_rr = (o.suspension_velocity_rr - lastSimHubFrameData.suspension_velocity_rr) / dt

  o.wheel_speed_fl = getWheelSpeed(wheelsByName["FL"])
  o.wheel_speed_fr = getWheelSpeed(wheelsByName["FR"])
  o.wheel_speed_rl = getWheelSpeed(wheelsByName["RL"])
  o.wheel_speed_rr = getWheelSpeed(wheelsByName["RR"])

  o.wheel_RPS_fl = getWheelRPS(wheelsByName["FL"])
  o.wheel_RPS_fr = getWheelRPS(wheelsByName["FR"])
  o.wheel_RPS_rl = getWheelRPS(wheelsByName["RL"])
  o.wheel_RPS_rr = getWheelRPS(wheelsByName["RR"])

  o.wheel_slip_fl = getLastSlip(wheelRotatorsByName["FL"])
  o.wheel_slip_fr = getLastSlip(wheelRotatorsByName["FR"])
  o.wheel_slip_rl = getLastSlip(wheelRotatorsByName["RL"])
  o.wheel_slip_rr = getLastSlip(wheelRotatorsByName["RR"])

  o.wheel_contactMaterial_fl = getContactMaterial(wheelsContactByName["FL"])
  o.wheel_contactMaterial_fr = getContactMaterial(wheelsContactByName["FR"])
  o.wheel_contactMaterial_rl = getContactMaterial(wheelsContactByName["RL"])
  o.wheel_contactMaterial_rr = getContactMaterial(wheelsContactByName["RR"])

  o.wheel_contactDepth_fl = getContactDepth(wheelsContactByName["FL"])
  o.wheel_contactDepth_fr = getContactDepth(wheelsContactByName["FR"])
  o.wheel_contactDepth_rl = getContactDepth(wheelsContactByName["RL"])
  o.wheel_contactDepth_rr = getContactDepth(wheelsContactByName["RR"])

  o.wheel_isRubberTire_fl = getIsRubberTire(wheelsContactByName["FL"])
  o.wheel_isRubberTire_fr = getIsRubberTire(wheelsContactByName["FR"])
  o.wheel_isRubberTire_rl = getIsRubberTire(wheelsContactByName["RL"])
  o.wheel_isRubberTire_rr = getIsRubberTire(wheelsContactByName["RR"])

  o.wheel_isDeflated_fl = getIsDeflated(wheelRotatorsByName["FL"])
  o.wheel_isDeflated_fr = getIsDeflated(wheelRotatorsByName["FR"])
  o.wheel_isDeflated_rl = getIsDeflated(wheelRotatorsByName["RL"])
  o.wheel_isDeflated_rr = getIsDeflated(wheelRotatorsByName["RR"])

  o.brake_coreTemperature_fl = getThermal("FL", "brakeCoreTemperature")
  o.brake_coreTemperature_fr = getThermal("FR", "brakeCoreTemperature")
  o.brake_coreTemperature_rl = getThermal("RL", "brakeCoreTemperature")
  o.brake_coreTemperature_rr = getThermal("RR", "brakeCoreTemperature")

  o.brake_surfaceTemperature_fl = getThermal("FL", "brakeSurfaceTemperature")
  o.brake_surfaceTemperature_fr = getThermal("FR", "brakeSurfaceTemperature")
  o.brake_surfaceTemperature_rl = getThermal("RL", "brakeSurfaceTemperature")
  o.brake_surfaceTemperature_rr = getThermal("RR", "brakeSurfaceTemperature")

  -- Pack E90 extended signals safely into official unused reserved_1..4 slots (float-safe up to 2^23)
  local checkEng = bval(ev.checkengine) or bval(ev.checkengineCustom) or engDmg
  local cruiseOn = bval(ev.cruiseControlActive)
  local batWarn = (ignLevel >= 2 and not isEV and not bval(ev.engineRunning) and curRpm < 50)
  local dFL = bval(ev.door_FL_coupler_notAttached) or bval(ev.doorFLCoupler_notAttached) or bval(ev.doorLCoupler_notAttached) or bval(ev.door_L_coupler_notAttached) or (bval(ev.doorsOpen) and not bval(ev.door_FR_coupler_notAttached))
  local dFR = bval(ev.door_FR_coupler_notAttached) or bval(ev.doorFRCoupler_notAttached) or bval(ev.doorRCoupler_notAttached) or bval(ev.door_R_coupler_notAttached)
  local dRL = bval(ev.door_RL_coupler_notAttached) or bval(ev.doorRLCoupler_notAttached)
  local dRR = bval(ev.door_RR_coupler_notAttached) or bval(ev.doorRRCoupler_notAttached)
  local dHood = bval(ev.hoodLatchCoupler_notAttached) or bval(ev.hoodCatchCoupler_notAttached)
  local dTrunk = bval(ev.trunkCoupler_notAttached) or bval(ev.tailgateCoupler_notAttached)
  local overheat = bval(ev.coolant) or (wTemp >= 115) or (damageTracker and damageTracker.getDamage and (damageTracker.getDamage("engine", "coolantHot") or damageTracker.getDamage("engine", "radiatorLeak")))
  local lowFuelW = bval(ev.lowfuel) or (fuelRatio <= 0.10)

  local flags = 0
  if checkEng   then flags = flags + 1 end
  if cruiseOn   then flags = flags + 2 end
  if escOff     then flags = flags + 4 end
  if oilWarn    then flags = flags + 8 end
  if batWarn    then flags = flags + 16 end
  if lowBeam    then flags = flags + 32 end
  if highBeam   then flags = flags + 64 end
  if frontFog   then flags = flags + 128 end
  if rearFog    then flags = flags + 256 end
  if brakeLight then flags = flags + 512 end
  if handbrake  then flags = flags + 1024 end
  if dFL        then flags = flags + 2048 end
  if dFR        then flags = flags + 4096 end
  if dRL        then flags = flags + 8192 end
  if dRR        then flags = flags + 16384 end
  if dHood      then flags = flags + 32768 end
  if dTrunk     then flags = flags + 65536 end
  if overheat   then flags = flags + 131072 end
  if isEV       then flags = flags + 262144 end
  if shiftNow   then flags = flags + 524288 end
  flags = flags + ((bit.band(floor(ignLevel), 3)) * 1048576)

  o.reserved_1 = flags
  o.reserved_2 = floor(((ev.cruiseControlTarget or 0) * 3.6) + 0.5)
  o.reserved_3 = floor(max(0, min(30000, smoothFuelUlSec)) + 0.5)
  o.reserved_4 = floor((fuelRatio * 100.0) * 10 + 0.5) / 10.0

  lastSimHubFrameData.suspension_position_fl = o.suspension_position_fl
  lastSimHubFrameData.suspension_position_fr = o.suspension_position_fr
  lastSimHubFrameData.suspension_position_rl = o.suspension_position_rl
  lastSimHubFrameData.suspension_position_rr = o.suspension_position_rr
  lastSimHubFrameData.rollRate = rollRate
  lastSimHubFrameData.pitchRate = pitchRate
  lastSimHubFrameData.yawRate = yawRate
end

M.init = init
M.reset = reset
M.getAddress = getAddress
M.getPort = getPort
M.getMaxUpdateRate = getMaxUpdateRate
M.getStructDefinition = getStructDefinition
M.fillStruct = fillStruct
M.isPhysicsStepUsed = isPhysicsStepUsed

return M
