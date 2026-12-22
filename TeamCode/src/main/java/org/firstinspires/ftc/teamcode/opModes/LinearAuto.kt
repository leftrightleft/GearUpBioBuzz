package org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.opModes

import android.util.Log
import com.qualcomm.hardware.lynx.LynxModule
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode
import org.firstinspires.ftc.teamcode.GerthaHardwareMap
import org.firstinspires.ftc.teamcode.GerthaHardwareMap.*
import org.firstinspires.ftc.teamcode.ShooterImpl
import org.firstinspires.ftc.teamcode.hardware.RobotPose
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.AimingMachine
//import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.AimingMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.DriveMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.GamepadState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.IntakeShootMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RampMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RobotState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.StopCondition
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.StopConditions
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.utils.StaticStore
import kotlin.math.abs
import kotlin.math.hypot

abstract class LinearAuto(private val isRed: Boolean) : LinearOpMode() {

    lateinit var hw: GerthaHardwareMap

    enum class State{
        DRIVE_TO_SCORE,
        DRIVE_TO_LEFT_SCORE,
        SCAN_HIVE,
        DRIVE_TO_SCAN_POS,
        SHOOT,
        DRIVE_TO_DRIVER_FLOWER,
        PICKUP_DRIVER_FLOWER,
        OUT_OTHER_FLOWER,
        DRIVE_TO_OTHER_FLOWER,
        PICKUP_OTHER_FLOWER,
        WAYPOINT_OUT_OTHER_FLOWER,
        DRIVE_INTO_OTHER_FLOWER,
        DRIVE_TO_GARDEN,
        PICKUP_GARDEN,
        HIVE_WAYPOINT_1,
        HIVE_WAYPOINT_2,
        UNDER_WAYPOINT,
        PARK,
        WAIT_FOR_RIGHT_TIP,
        WAIT_FOR_LEFT_TIP,
        WAIT_FOR_TIME,
        WAIT_UNDER_HIVE,
        PREPARK,
        DONE
    }

    open val autoSequence = listOf(
        State.DRIVE_TO_SCORE,
        State.SHOOT,
        State.DRIVE_TO_GARDEN,
        State.PICKUP_GARDEN,
        State.DRIVE_TO_SCAN_POS,
        State.SCAN_HIVE,
        State.DRIVE_TO_SCORE,
        State.SHOOT,
        State.DRIVE_TO_OTHER_FLOWER,
        State.PICKUP_OTHER_FLOWER,
        State.SCAN_HIVE,
        State.SHOOT,
        State.DRIVE_TO_DRIVER_FLOWER,
        State.PICKUP_DRIVER_FLOWER,
        State.SCAN_HIVE,
        State.DRIVE_TO_SCORE,
        State.SCAN_HIVE,
        State.SHOOT,
        State.PREPARK,
        State.PARK
    )

    private var currentIndex = 0

    lateinit var state: State
    var prevState = State.DONE

    var justTransitioned = true

    lateinit var robotState: RobotState

    private var conditionContiniousStartTimeNs: Long = 0L
    private var stateStartTimeNs: Long = 0L

    private var autoStartTimeNs: Long = 0L

    private var emptyLoops = 0
    private var totalLoops = 0

    var poseSet = PoseSet(isRed)
    open var startPose: RobotPose = poseSet.CLOSE_START

    var parkLeft = false


    override fun runOpMode() {

        state = autoSequence[currentIndex]

        hw = GerthaHardwareMap(hardwareMap)

        robotState = RobotState(hw, isRed, true, poseSet)
        robotState.init(startPose)

        val gamepadState = GamepadState(gamepad1, gamepad2)

        //create state machines
        val shooterImpl = ShooterImpl(hw)
        val driveMachine = DriveMachine(hw)
        val intakeShootMachine = IntakeShootMachine(hw, isAuto = true)
        val rampMachine = RampMachine(hw)
        val aimingMachine = AimingMachine(hw, poseSet, robotState)
        //aim

        //prep to bulk read
        val lynxModules = hardwareMap.getAll(LynxModule::class.java)
        for (module in lynxModules) {
            module.bulkCachingMode = LynxModule.BulkCachingMode.MANUAL
        }

        driveMachine.init(robotState)
        intakeShootMachine.init()
        rampMachine.init()
        aimingMachine.init()

        //remover roll to starting pose
        while(opModeInInit()){
            robotState.update()
            val leftRight = if (parkLeft) "left" else "right"
            telemetry.addLine("parking: $leftRight")
            telemetry.addData("ppx", robotState.ppX)
            telemetry.addData("ppy", robotState.ppY)
            telemetry.addData("ppa", robotState.ppThetaDeg)
            telemetry.update()
            gamepadState.update()

            if(gamepadState.rb1) {
                parkLeft = !parkLeft
            }

        }

        waitForStart()
        aimingMachine.state = AimingMachine.State.AUTO
        aimingMachine.setHardcode(AUTO_SHOOT_SPEED)
        driveMachine.state = DriveMachine.State.PID2POINT
        driveMachine.removerImpl.init(
            robotState.ppRobotPose,
            robotState.ppRobotPose
        )

        autoStartTimeNs = System.nanoTime()

        var parking = false




        while (opModeIsActive()) {

            if (getElapsedSec(autoStartTimeNs) >= 26.0 && !parking && state != State.DONE){
                state = State.PREPARK
                currentIndex = autoSequence.size -2
                parking = true
            }

            for (module in lynxModules) {
                module.clearBulkCache()
            }
            robotState.update()
            gamepadState.update() //need for auto??

            justTransitioned = (state != prevState)
            prevState = state

            if (justTransitioned){
                clearTimers()
            }


            when (state) {
                State.DRIVE_TO_SCORE -> {
//                    robotState.liveUpdate = true
                    if (justTransitioned){
                        if (abs(robotState.ppY - (poseSet.SCORE_RIGHT_B.y - 7.22)) < 10.0) {
                            Log.i("DRIVINGTOSCORE", "drove under")
                            val scoringPose = if (robotState.rightHive) poseSet.SCORE_RIGHT_B else poseSet.SCORE_LEFT_B
                            if (distance(poseSet.SCORE_RIGHT_B) > 80.0) {
                                aimingMachine.autoAngleDeg = 0.0
                                state = State.UNDER_WAYPOINT
                                continue
                            }
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                scoringPose,
                                stopCond = StopConditions.Roughly,
                                farStrafe = true,
                                rotateBack = true
                            )
                        }
                        else {
                            if (robotState.rightHive){
                                Log.i("DRIVINGTOSCORE", "drove around")
                                if (distance(poseSet.SCORE_RIGHT_B) > 80.0) {
                                    state = State.HIVE_WAYPOINT_1
                                    continue
                                }
                                Log.i("driveToScore", "driving to right side when hive " + robotState.rightHive.toString())
                                driveMachine.removerImpl.init(
                                    robotState.ppRobotPose,
                                    poseSet.SCORE_RIGHT_B,
                                    stopCond = StopConditions.Roughly
                                )
                            }
                            else {
                                if(distance(poseSet.SCORE_LEFT_B) > 80.0) {
                                    state = State.HIVE_WAYPOINT_1
                                    continue
                                }
                                Log.i("driveToScore", "driving to left side when hive " + robotState.rightHive.toString())
                                driveMachine.removerImpl.init(
                                    robotState.ppRobotPose,
                                    poseSet.SCORE_LEFT_B,
                                    stopCond =  StopConditions.Roughly
                                )
                                aimingMachine.autoAngleDeg = 10.0
//                                aimingMachine.setHardcode(840.0)

                            }
                        }
                    }
                    if ((getElapsedSec(stateStartTimeNs) > 0.5) && (rampMachine.state != RampMachine.State.UP)){
                        rampMachine.state = RampMachine.State.UP
                    }
                    if (driveMachine.removerImpl.finished){
//                        robotState.liveUpdate = false
                        nextState()
                    }
                }
                State.SHOOT -> {
                    if (justTransitioned){
                        intakeShootMachine.state = IntakeShootMachine.State.PRE_SHOOT
                    }
                    if (intakeShootMachine.state == IntakeShootMachine.State.OFF){
                        aimingMachine.autoAngleDeg = 0.0
                        nextState()
                        aimingMachine.setHardcode(AUTO_SHOOT_SPEED)

                    }
                }
                State.DRIVE_TO_DRIVER_FLOWER -> {
                    if (justTransitioned){
//                        robotState.liveUpdate = true
                        if (distance(poseSet.DRIVER_FLOWER_PRESCORE) > 50) {
                            state = State.HIVE_WAYPOINT_1
                        }
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.DRIVER_FLOWER_PRESCORE,
                            stopCond = StopConditions.Waypoint
                        )
                        aimingMachine.autoAngleDeg = 0.0
                    }
                    if (distance(poseSet.DRIVER_FLOWER_PRESCORE) < 20.0){
                        rampMachine.state = RampMachine.State.FLOWER_INTAKE
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.PICKUP_DRIVER_FLOWER -> {
                    if (justTransitioned){
//                        robotState.liveUpdate = true
                        intakeShootMachine.state = IntakeShootMachine.State.ON
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.DRIVER_FLOWER_INTAKE
                        )
                    }
                    if (intakeShootMachine.state == IntakeShootMachine.State.OFF || getElapsedSec(stateStartTimeNs) > 3.0) {
                        if (getElapsedSec(stateStartTimeNs)> 3){
                            Log.i("autotimeout", "timed out-----")
                        }
//                        robotState.liveUpdate = false
                        aimingMachine.autoAngleDeg = 0.0
                        nextState()
                    }
                }
                State.DRIVE_TO_OTHER_FLOWER -> {
                    if (justTransitioned){
//                        aimingMachine.setHardcode(840.0)
                        if (distance(poseSet.OTHER_FLOWER_PRESCORE) > 80.0) {
                            state = State.HIVE_WAYPOINT_1
                            continue
                        }
                        if (distance(poseSet.OTHER_FLOWER_PRESCORE) > 30) {
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.OTHER_FLOWER_PRESCORE,
                                stopCond = StopConditions.Roughly
                            )
                        } else{
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.OTHER_FLOWER_PRESCORE,
                                stopCond = StopConditions.Roughly
                            )
                        }
                    }
                    if (distance(poseSet.OTHER_FLOWER_PRESCORE) < 10.0){
                        rampMachine.state = RampMachine.State.FLOWER_INTAKE
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.PICKUP_OTHER_FLOWER -> {
                    if (justTransitioned){
//                        robotState.liveUpdate = true

                        intakeShootMachine.state = IntakeShootMachine.State.ON
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.OTHER_FLOWER_INTAKE
                        )
                        aimingMachine.autoAngleDeg = 20.0
                    }
                    if (intakeShootMachine.state == IntakeShootMachine.State.OFF || getElapsedSec(stateStartTimeNs) > 3.0) {
                        nextState()
//                        robotState.liveUpdate = false
                    }
                }
                State.WAYPOINT_OUT_OTHER_FLOWER -> {
                    if (justTransitioned) {
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.OTHER_FLOWER_OUT,
                            stopCond = StopConditions.Waypoint
                        )
                    }

                    if(driveMachine.removerImpl.finished) {
                        rampMachine.state = RampMachine.State.UP
                        nextState()
                    }
                }
                State.DRIVE_TO_GARDEN -> {
                    if (justTransitioned) {
                        if (distance(poseSet.PREGARDEN) > 60.0){
                            state = State.HIVE_WAYPOINT_1
                        }
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.PREGARDEN
                        )
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.PICKUP_GARDEN -> {
                    if (justTransitioned){
                        intakeShootMachine.state = IntakeShootMachine.State.ON
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.GARDEN
                        )
                    }
                    if (intakeShootMachine.state == IntakeShootMachine.State.OFF || getElapsedSec(stateStartTimeNs) > 1.5) {
                        nextState()
                    }
                }
                State.HIVE_WAYPOINT_1 -> {
                    if (justTransitioned){
                        if (distance(poseSet.HIVE_WAYPOINT_RIGHT) < distance(poseSet.HIVE_WAYPOINT_LEFT)){
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                RobotPose(poseSet.HIVE_WAYPOINT_RIGHT.x, poseSet.HIVE_WAYPOINT_RIGHT.y, robotState.ppThetaRad),
                                stopCond = StopConditions.Waypoint
                            )
                        } else {
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                RobotPose(poseSet.HIVE_WAYPOINT_LEFT.x, poseSet.HIVE_WAYPOINT_LEFT.y, robotState.ppThetaRad),
                                stopCond = StopConditions.Waypoint
                            )
                        }
                    }
                    if ((getElapsedSec(stateStartTimeNs) > 0.5) && (rampMachine.state != RampMachine.State.UP)){
                        rampMachine.state = RampMachine.State.UP
                    }
                    if (driveMachine.removerImpl.finished){
                        if (autoSequence[currentIndex] == State.DRIVE_TO_DRIVER_FLOWER) {
                            state = autoSequence[currentIndex]
                            continue
                        }
                        state = State.HIVE_WAYPOINT_2
                    }
                }
                State.HIVE_WAYPOINT_2 -> {
                    if (justTransitioned) {
                        if (distance(poseSet.HIVE_WAYPOINT_RIGHT) < distance(poseSet.HIVE_WAYPOINT_LEFT)){
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.HIVE_WAYPOINT_LEFT,
                                stopCond = StopConditions.Waypoint
                            )
                        } else {
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.HIVE_WAYPOINT_RIGHT,
                                stopCond = StopConditions.Waypoint
                            )
                        }
                    }
                    if ((getElapsedSec(stateStartTimeNs) > 0.5) && (rampMachine.state != RampMachine.State.UP)){
                        rampMachine.state = RampMachine.State.UP
                    }
                    if (driveMachine.removerImpl.finished){
                        if (autoSequence[currentIndex] == State.SCAN_HIVE){
                            state = State.DRIVE_TO_SCORE
                        } else {
                            state = autoSequence[currentIndex]
                        }

                    }
                }
                State.UNDER_WAYPOINT -> {
                    if (justTransitioned) {
                        rampMachine.state = RampMachine.State.UP
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.UNDER_WAYPOINT,
                            stopCond = StopConditions.Waypoint,
                        )
                    }

                    if (driveMachine.removerImpl.finished){
                        if (autoSequence[currentIndex] == State.SCAN_HIVE){
                            state = State.DRIVE_TO_SCORE
                        } else {
                            state = autoSequence[currentIndex]
                        }

                    }
                }
                State.PARK -> {
                    if (justTransitioned) {
                        rampMachine.state = RampMachine.State.UP
                        if(parkLeft){
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.PARK_LEFT
                            )
                        }
                        else {
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.PARK_RIGHT
                            )
                        }

                    }
                    if (driveMachine.removerImpl.finished){
                        state = State.DONE
                    }
                }
                State.DONE -> {
                    StaticStore.mark()
                }
                State.SCAN_HIVE -> {
                    if (justTransitioned) {
                        robotState.liveUpdate = true
                        emptyLoops = 0
                        totalLoops = 0
                    }
                    totalLoops += 1
                    if (!robotState.isNotEmpty || robotState.onlySeesOtherColor) {
                        emptyLoops += 1
                    } else {
                        emptyLoops = 0
                    }

                    if (totalLoops >= 5) {
                        if (emptyLoops >=2 ){
                            Log.i("auto", "flipped")
                            if (distance(poseSet.GARDEN_LOOK) < 5.0 || distance(poseSet.DRIVER_FLOWER_INTAKE) < 5.0) {
                                robotState.rightHive = false
                            } else if (distance(poseSet.OTHER_FLOWER_INTAKE) < 5.0) {
                                robotState.rightHive = true
                            }
                            else
                            {
                                robotState.rightHive = !robotState.rightHive
                            }
                        }
                        if (!robotState.rightHive && distance(poseSet.OTHER_FLOWER_INTAKE) < 7.0){
                            nextState()
                            robotState.liveUpdate = false
                        } else {
                            state = State.DRIVE_TO_SCORE
                            robotState.liveUpdate = false
                        }
                    }
                    }

                State.WAIT_FOR_RIGHT_TIP -> {
                    if (justTransitioned){
                        robotState.liveUpdate = true
                    }
                    if(robotState.rightHive) {
                        if (conditionContiniousStartTimeNs == 0L){
                            conditionContiniousStartTimeNs = System.nanoTime()
                        } else if (getElapsedSec(conditionContiniousStartTimeNs) > 0.4){
                            nextState()
                        }
                    } else {
                        conditionContiniousStartTimeNs = 0L
                    }
                }
                State.WAIT_FOR_LEFT_TIP -> {
                    if (justTransitioned){
                        robotState.liveUpdate = true
                    }
                    if(!robotState.rightHive) {
                        if (conditionContiniousStartTimeNs == 0L){
                            conditionContiniousStartTimeNs = System.nanoTime()
                        } else if (getElapsedSec(conditionContiniousStartTimeNs) > 0.4){
                            nextState()
                        }
                    } else {
                        conditionContiniousStartTimeNs = 0L
                    }
                    if(getElapsedSec(stateStartTimeNs) > 10.0) {
                        nextState()
                    }
                }
                State.WAIT_FOR_TIME -> {
                    if (getElapsedSec(stateStartTimeNs) >= 15.0){
                        nextState()
                    }

                }
                State.DRIVE_TO_LEFT_SCORE -> {
                    if (justTransitioned){
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.SCORE_LEFT_B
                        )
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.WAIT_UNDER_HIVE -> {
                    if (justTransitioned){
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.UNDER_HIVE
                        )
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.DRIVE_TO_SCAN_POS -> {
                    if (justTransitioned) {
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.DRIVER_FLOWER_PRESCORE,
                            stopCond = StopConditions.Waypoint
                        )
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.PREPARK -> {
                    if (justTransitioned){
                        if (distance(poseSet.PARK_WAYPOINT_LEFT) > 60.0){
                            state = State.HIVE_WAYPOINT_1
                        }
                        if(parkLeft){
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.PARK_WAYPOINT_LEFT,
                                stopCond = StopConditions.Waypoint
                            )
                        }else{
                            driveMachine.removerImpl.init(
                                robotState.ppRobotPose,
                                poseSet.PARK_WAYPOINT_RIGHT,
                                stopCond = StopConditions.Waypoint
                            )
                        }

                    }
                    if (driveMachine.removerImpl.finished){
                        state = autoSequence[autoSequence.size -1]
                    }
                    if (getElapsedSec(stateStartTimeNs) > 0.5){
                        rampMachine.state = RampMachine.State.UP
                    }
                }
                State.OUT_OTHER_FLOWER -> {
                    if (justTransitioned) {
                        rampMachine.state = RampMachine.State.UP
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.OTHER_FLOWER_PRESCORE,
                            stopCond = StopConditions.Waypoint
                        )
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                    }
                }
                State.DRIVE_INTO_OTHER_FLOWER -> {
                    if (justTransitioned) {
                        robotState.liveUpdate = true

                        intakeShootMachine.state = IntakeShootMachine.State.ON
                        aimingMachine.autoAngleDeg = 20.0
                        driveMachine.removerImpl.init(
                            robotState.ppRobotPose,
                            poseSet.OTHER_FLOWER_INTAKE,
                            stopCond = StopConditions.Waypoint
                        )
                    }
                    if (driveMachine.removerImpl.finished){
                        nextState()
                        robotState.liveUpdate = false
                    }
                }

            }

            driveMachine.update(robotState, gamepadState)
            intakeShootMachine.update(robotState, gamepadState)
            rampMachine.update(gamepadState)
            aimingMachine.update(robotState,gamepadState)

            telemetry.addData("targetx", driveMachine.removerImpl.target.x)
            telemetry.addData("targety", driveMachine.removerImpl.target.y)
            telemetry.addData("currentX", robotState.ppX)
            telemetry.addData("currentY", robotState.ppY)
            telemetry.addData("currentA", robotState.ppThetaDeg)
            telemetry.update()

            Log.i("state", state.toString())
            Log.i("removerImpl", driveMachine.removerImpl.finished.toString())

        }
        StaticStore.mark()
    }
    fun nextState(){
        currentIndex++
        state = autoSequence.getOrElse(currentIndex) {State.DONE}
    }

    fun distance(point: RobotPose): Double {
        val dx = robotState.ppX - point.x
        val dy = robotState.ppY - point.y

        val dist = hypot(dx, dy)

        return (dist)
    }

    private fun getElapsedSec(startTimeNs: Long): Double {
        return (System.nanoTime() - startTimeNs) / 1_000_000_000.0
    }

    private fun clearTimers() {
        val now = System.nanoTime()
        conditionContiniousStartTimeNs = 0L
        stateStartTimeNs = now
    }

}